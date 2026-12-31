"""Measure the finished board: the numbers behind the layout review that KiCad's DRC does not give.

- power paths: the narrowest copper between two pins, and the current it carries at 10 degC rise
- crystal and USB traces: length, vias, difference between the pair
- return path: how far each signal via is from a ground via, and which traces cross the gap in the
  power plane
- distances of the motion sensors and barometer from heat, switching noise and the screws

Writes reports/hardware/layout_check.md. Run with KiCad's Python, from the repo root:
    "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" hardware/gen/check_layout.py
"""

from __future__ import annotations

import heapq
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
import pcbnew  # noqa: E402
from board_common import PCB, ROOT, short  # noqa: E402
from build_board import MM, to_mm  # noqa: E402
from copper import ISLAND  # noqa: E402
from layout import HALF, HOLE_XY  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
CELL = 0.025
N = int(round(2 * HALF / CELL)) + 1
OUT = ROOT / "reports" / "hardware" / "layout_check.md"

BUDGET = json.loads((ROOT / "reports" / "design_calcs.json").read_text(encoding="utf-8"))["budget"]
# worst-case current of each path in A. Battery side: an empty 2S pack (6.0 V) and an assumed
# regulator efficiency of 85 %. USB: the 0.5 A a USB 2.0 port must supply.
NEED = {"5v": BUDGET["i_5v_worst"], "3v3": BUDGET["i_3v3_worst"], "usb": 0.5,
        "half": BUDGET["i_5v_worst"] / 2,
        "bat": BUDGET["i_5v_worst"] * 5.05 / 0.85 / 6.0}
SH_CONTACT_A = 1.0          # JST SH series, rated current per contact (docs/RESEARCH_LOG.md, W19)


def trace_current(width, k=0.048, thickness=0.035, rise=10.0):
    """IPC-2221 current for an outer-layer trace width in mm (same formula as the calculations)."""
    area = width * thickness / 0.0254 ** 2          # square mils
    return k * rise ** 0.44 * area ** 0.725


def merged_gaps(board, layer):
    """Openings in a plane that more than one via shares: (longest side, centre, number of vias)."""
    lid = board.GetLayerID(layer)
    fill = pcbnew.SHAPE_POLY_SET()
    for z in board.Zones():
        if z.IsOnLayer(lid) and not z.GetIsRuleArea():
            fill.Append(z.GetFilledPolysList(lid))
    fill.Simplify()
    spots = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    out = []
    for i in range(fill.OutlineCount()):
        for k in range(fill.HoleCount(i)):
            hole = fill.Hole(i, k)
            inside = sum(1 for p in spots if hole.PointInside(p))
            if inside > 1:
                box = hole.BBox()
                out.append((max(pcbnew.ToMM(box.GetWidth()), pcbnew.ToMM(box.GetHeight())),
                            to_mm(box.GetCenter()), inside))
    return sorted(out, reverse=True)


def polygons(board, net, layer):
    lid = board.GetLayerID(layer)
    out = pcbnew.SHAPE_POLY_SET()
    for item in [*board.GetPads(), *board.GetTracks()]:
        if item.GetNetname() == net and item.IsOnLayer(lid):
            item.TransformShapeToPolygon(out, lid, 0, MM(0.005), pcbnew.ERROR_INSIDE)
    for z in board.Zones():
        if z.GetNetname() == net and z.IsOnLayer(lid):
            out.Append(z.GetFilledPolysList(lid))
    return out


def raster(polys):
    img = Image.new("1", (N, N))
    draw = ImageDraw.Draw(img)
    for i in range(polys.OutlineCount()):
        line = polys.Outline(i)
        pts = [to_mm(line.CPoint(k)) for k in range(line.PointCount())]
        draw.polygon([((x + HALF) / CELL, (y + HALF) / CELL) for x, y in pts], fill=1, outline=1)
        for h in range(polys.HoleCount(i)):
            hole = polys.Hole(i, h)
            pts = [to_mm(hole.CPoint(k)) for k in range(hole.PointCount())]
            draw.polygon([((x + HALF) / CELL, (y + HALF) / CELL) for x, y in pts], fill=0)
    return np.array(img)


def edge_distance(mask, reach=2.0):
    """Distance in mm from each copper cell to the nearest cell without copper, up to `reach`."""
    k = int(reach / CELL)
    row = np.where(mask, k, 0).astype(np.int32)
    for step in (1, -1):                        # one-dimensional distance along each row
        best = row.copy()
        cols = range(1, N) if step == 1 else range(N - 2, -1, -1)
        for c in cols:
            best[:, c] = np.minimum(row[:, c], best[:, c - step] + 1)
        row = np.minimum(row, best)
    sq = row ** 2
    full = sq.copy()
    for d in range(1, k + 1):
        full[d:] = np.minimum(full[d:], sq[:-d] + d * d)
        full[:-d] = np.minimum(full[:-d], sq[d:] + d * d)
    return np.sqrt(full) * CELL


def narrowest(board, net, start, goals):
    """Width of the narrowest place on the widest path from one pin to any of the goal pins."""
    depth = np.stack([edge_distance(raster(polygons(board, net, layer))) for layer in LAYERS])
    joins = set()
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA" and t.GetNetname() == net:
            x, y = to_mm(t.GetPosition())
            joins.add((int(round((y + HALF) / CELL)), int(round((x + HALF) / CELL))))

    def cells(pad):
        x, y = to_mm(pad.GetPosition())
        lid = next(i for i, name in enumerate(LAYERS) if pad.IsOnLayer(board.GetLayerID(name)))
        return lid, int(round((y + HALF) / CELL)), int(round((x + HALF) / CELL))

    first = cells(start)
    # a pin's own pad and the first 0.3 mm beside it are as wide as the pin allows: not counted
    inside_pads = [p.GetBoundingBox() for p in (start, *goals)]
    for b in inside_pads:
        b.Inflate(MM(0.3))
    goal = {cells(p) for p in goals}
    best = {first: 9.0}
    heap = [(-9.0, first)]

    def free(_, r, c):
        p = pcbnew.VECTOR2I(MM(c * CELL - HALF + 100), MM(r * CELL - HALF + 100))
        return any(b.Contains(p) for b in inside_pads)

    while heap:
        w, node = heapq.heappop(heap)
        w = -w
        if node in goal:
            return w
        if w < best[node]:
            continue
        layer, r, c = node
        near = [(layer, r + a, c + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
        if (r, c) in joins:
            near += [(m, r, c) for m in range(4) if m != layer]
        for n in near:
            if not (0 <= n[1] < N and 0 <= n[2] < N) or depth[n] <= 0:
                continue
            width = min(w, 9.0 if n[0] != layer or free(*n) else 2 * float(depth[n]) - CELL)
            if width > best.get(n, 0):
                best[n] = width
                heapq.heappush(heap, (-width, n))
    return 0.0


def pt_seg(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    q = vx * vx + vy * vy
    t = 0.0 if q == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / q))
    return math.dist(p, (a[0] + t * vx, a[1] + t * vy))


def crosses(a, b, outline):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return any(side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0
               for c, d in zip(outline, outline[1:] + outline[:1], strict=True))


def main():
    board = pcbnew.LoadBoard(str(PCB))
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    full_name = {short(p.GetNetname()): p.GetNetname() for p in board.GetPads()}

    def pads(ref, *nums):
        return [p for p in fps[ref].Pads() if p.GetNumber() in nums]

    tracks = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA"]
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    length = {}
    for t in tracks:
        key = (short(t.GetNetname()), board.GetLayerName(t.GetLayer()))
        length[key] = length.get(key, 0) + pcbnew.ToMM(t.GetLength())
    net_vias = {}
    for v in vias:
        net_vias.setdefault(short(v.GetNetname()), []).append(to_mm(v.GetPosition()))

    out = ["# Layout measurements", "",
           "Generated by `hardware/gen/check_layout.py` from `hardware/kicad/dronefc.kicad_pcb`.", "",
           "## Copper", "", "| Layer | Trace length |", "| --- | --- |"]
    for layer in LAYERS:
        total = sum(v for (_, name), v in length.items() if name == layer)
        out.append(f"| {layer} | {total:.0f} mm |")
    ground = len(net_vias["GND"])
    out += ["", f"- Vias: {len(vias)}, of which {ground} on ground",
            f"- Narrowest trace: {min(pcbnew.ToMM(t.GetWidth()) for t in tracks):.2f} mm",
            f"- Smallest via hole: {min(pcbnew.ToMM(v.GetDrillValue()) for v in vias):.2f} mm", ""]

    paths = [
        ("VBAT_IN", pads("TP7", "1")[0], pads("Q1", "1"), "battery solder pad to MOSFET", "bat"),
        ("VBAT_IN", pads("J1", "1")[0], pads("Q1", "1"), "ESC connector to MOSFET", "bat"),
        ("VBAT", pads("Q1", "5")[0], pads("U2", "13"), "MOSFET to 5 V regulator, west input", "bat"),
        ("VBAT", pads("Q1", "5")[0], pads("U2", "4"), "MOSFET to 5 V regulator, east input", "bat"),
        ("SW5", pads("U2", "8")[0], pads("L1", "1"), "5 V switch node to inductor", "5v"),
        ("+5V_REG", pads("L1", "2")[0], pads("U3", *[p.GetNumber() for p in fps["U3"].Pads()
                                                 if short(p.GetNetname()) == "+5V_REG"]),
         "inductor to 5 V power switch", "5v"),
        ("+5V", pads("U3", "2")[0], pads("C11", "1"), "5 V power switch, output pin 2, to capacitor",
         "half"),
        ("+5V", pads("U3", "7")[0], pads("C11", "1"), "5 V power switch, output pin 7, to capacitor",
         "half"),
        ("VBUS", pads("J3", "A4")[0], [p for p in fps["U3"].Pads() if short(p.GetNetname()) == "VBUS"],
         "USB connector to 5 V power switch", "usb"),
        ("SW3", [p for p in fps["U4"].Pads() if short(p.GetNetname()) == "SW3"][0],
         [p for p in fps["L2"].Pads() if short(p.GetNetname()) == "SW3"],
         "3.3 V switch node to inductor", "3v3"),
        ("+3V3", [p for p in fps["L2"].Pads() if short(p.GetNetname()) == "+3V3"][0], pads("C14", "1"),
         "3.3 V inductor to output capacitor", "3v3"),
    ]
    out += ["## Power paths", "",
            "The narrowest place on the widest route between two pins, without the pads and the first "
            "0.3 mm beside them, which are only as wide as the pin. The current is "
            "what a trace of that width carries at 10 °C rise (IPC-2221, outer layer).", "",
            "| Path | Net | Narrowest copper | Carries | Worst-case load | Vias on the net |",
            "| --- | --- | --- | --- | --- | --- |"]
    short_of = []
    for net, start, goals, what, load in paths:
        w = narrowest(board, full_name[net], start, goals)
        wide = "as wide as the pads" if w > 5 else f"{w:.2f} mm"
        carries = "" if w > 5 else f"{trace_current(w):.1f} A"
        out.append(f"| {what} | {net} | {wide} | {carries} | {NEED[load]:.2f} A | "
                   f"{len(net_vias.get(net, []))} |")
        if trace_current(w) < NEED[load]:
            short_of.append(what)
    out += ["", f"- Paths narrower than their load needs: {', '.join(short_of) or 'none'}"]

    out += ["", "## Battery pin of the ESC connector", "",
            f"The ESC connector J1 is a JST SH part rated {SH_CONTACT_A:.0f} A per contact, and one contact "
            "carries the battery current. Empty pack at 3.0 V per cell, regulator efficiency assumed 85 %.", "",
            "| Pack | Empty voltage | Current at the worst-case 5 V load | Largest 5 V load within the rating |",
            "| --- | --- | --- | --- |"]
    for cells in (2, 3, 4, 6):
        volts = 3.0 * cells
        out.append(f"| {cells}S | {volts:.1f} V | {NEED['bat'] * 6.0 / volts:.2f} A | "
                   f"{SH_CONTACT_A * volts * 0.85 / 5.05:.2f} A |")

    def total(net):
        return sum(v for (name, _), v in length.items() if name == net)

    dp, dm = total("USB_DP"), total("USB_DM")
    out += ["", "## Crystal and USB", "",
            "| Net | Trace length | Vias |", "| --- | --- | --- |"]
    for net in ("HSE_IN", "HSE_OUT", "USB_DP", "USB_DM"):
        out.append(f"| {net} | {total(net):.1f} mm | {len(net_vias.get(net, []))} |")
    out += ["", f"- USB pair: {abs(dp - dm):.1f} mm difference, about {abs(dp - dm) * 6.0:.0f} ps at "
            "6 ps/mm; one bit at USB full speed (12 Mbit/s) lasts 83000 ps", ""]

    gnd = net_vias["GND"]
    planes = ("GND", "+3V3", "+5V")
    far = []
    for net, spots in net_vias.items():
        if net not in planes:
            far += [(min(math.dist(p, g) for g in gnd), net) for p in spots]
    values = sorted(far)
    cross = sorted({short(t.GetNetname()) for t in tracks if board.GetLayerName(t.GetLayer()) == "B.Cu"
                    and short(t.GetNetname()) not in planes
                    and crosses(to_mm(t.GetStart()), to_mm(t.GetEnd()), ISLAND)})
    grounds = sorted((min(math.dist(to_mm(p.GetPosition()), g) for g in gnd), f"{r} pin {p.GetNumber()}")
                  for r, f in fps.items() for p in f.Pads()
                  if p.GetNetname() == "GND" and p.GetDrillSize().x == 0)
    gaps = merged_gaps(board, "In1.Cu")
    size, centre, count = gaps[0] if gaps else (0.0, (0.0, 0.0), 0)
    out += ["## Return path", "",
            f"- Ground plane openings shared by several vias: {len(gaps)}; the longest is {size:.1f} mm "
            f"({count} vias, at x {centre[0]:.1f}, y {centre[1]:.1f})",
            f"- {len(grounds)} surface ground pads; the nearest ground via is "
            f"{statistics.median(v for v, _ in grounds):.1f} mm from the pad centre in the median, "
            f"{grounds[-1][0]:.1f} mm at most ({grounds[-1][1]})",
            f"- {len(values)} signal and local supply vias; the nearest ground via is "
            f"{statistics.median(v for v, _ in values):.1f} mm away in the median, "
            f"{values[-1][0]:.1f} mm at most ({values[-1][1]})",
            f"- Bottom-layer traces that cross the gap between the 5 V and 3.3 V copper on In2.Cu: "
            f"{', '.join(cross) or 'none'}", ""]

    pos = {r: to_mm(f.GetPosition()) for r, f in fps.items()}
    out += ["## Sensors", "", "Centre-to-centre distance in mm.", "",
            "| Sensor | 5 V regulator U2 | 5 V inductor L1 | 3.3 V regulator U4 | 3.3 V inductor L2 | "
            "Processor U7 | Nearest screw | Board centre |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for ref, name in (("U8", "ICM-45686"), ("U9", "BMI088"), ("U10", "DPS368")):
        p = pos[ref]
        screw = min(math.dist(p, (a * HOLE_XY, b * HOLE_XY)) for a in (-1, 1) for b in (-1, 1))
        cols = [math.dist(p, pos[k]) for k in ("U2", "L1", "U4", "L2", "U7")] + [screw, math.hypot(*p)]
        out.append(f"| {name} | " + " | ".join(f"{c:.1f}" for c in cols) + " |")
    out += ["", "## Sensor directions", "",
            "Forward is the GPS side (the arrow on the board). The sensor axes follow from the pad "
            "positions on the board and the axis drawings in the datasheets (ICM-45686 DS-000489 "
            "Rev 1.1 figure 13, BMI088 Rev 1.9 figure 12).", "",
            "| Sensor | X axis points | Y axis points | Rotation needed | In `hwdef.dat` |",
            "| --- | --- | --- | --- | --- |"]
    hwdef = (ROOT / "firmware" / "hwdef" / "DroneFC-H743" / "hwdef.dat").read_text(encoding="utf-8")

    def middle(ref, *nums):
        spots = [to_mm(p.GetPosition()) for p in pads(ref, *nums)]
        return [statistics.mean(v) for v in zip(*spots, strict=True)]

    def points(ref, tail, tip):
        (x0, y0), (x1, y1) = middle(ref, *tail), middle(ref, *tip)
        if abs(x1 - x0) > abs(y1 - y0):
            return "right" if x1 > x0 else "left"
        return "back" if y1 > y0 else "front"

    # both parts sit underneath, so their Z axis points down, as in ArduPilot's body frame
    turns = {("front", "right"): "ROTATION_NONE", ("right", "back"): "ROTATION_YAW_90",
             ("back", "left"): "ROTATION_YAW_180", ("left", "front"): "ROTATION_YAW_270"}
    for ref, name, key, x_pins, y_pins in (
            ("U8", "ICM-45686", "Invensensev3", (("1", "2", "3", "4"), ("8", "9", "10", "11")),
             (("5", "6", "7"), ("12", "13", "14"))),
            ("U9", "BMI088", "BMI088", (("9", "15"), ("1", "7")), (("8",), ("16",)))):
        assert fps[ref].IsFlipped()
        x, y = points(ref, *x_pins), points(ref, *y_pins)
        have = next(ln.split()[-1] for ln in hwdef.splitlines() if ln.startswith(f"IMU {key}"))
        out.append(f"| {name} | {x} | {y} | {turns[x, y]} | {have} |")
        if have != turns[x, y]:
            raise SystemExit(f"{name}: hwdef.dat has {have}, the board needs {turns[x, y]}")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
