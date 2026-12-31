"""Build the board: rules, stack-up, outline, holes, every part, and the hand-drawn copper.

Positions come from hardware/gen/layout.py and the hand-drawn copper (regulators, battery path, USB,
crystal, inner planes) from hardware/gen/copper.py. Routing the other nets is route_board.py's job.

Run with KiCad's Python (it has pcbnew), from the repo root:
    "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" hardware/gen/build_board.py
Writes hardware/kicad/dronefc.kicad_pcb, dronefc.kicad_pro, dronefc.kicad_dru and
reports/hardware/placement.md.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pcbnew  # noqa: E402
from board_common import KICAD_DIR, PCB, ROOT, load_footprint, netlist, short  # noqa: E402
from copper import PLANES, POURS, SOLID, SOLID_PADS, TRACKS, VIAS  # noqa: E402
from layout import (  # noqa: E402
    CORNER_R,
    FIDUCIALS,
    HALF,
    HOLE_KEEP,
    HOLE_XY,
    LABEL_STRIPS,
    ON_EDGE,
    OVERHANG,
    PLACE,
)

CX = CY = 100.0          # board centre on the drawing sheet, mm
EDGE_KEEP = 0.24         # courtyard to board edge
MM = pcbnew.FromMM


# ----------------------------------------------------------------------------- project file
NETCLASSES = [
    # name, track, clearance, via diameter, via drill, nets
    # 0.1 mm track and space, 0.45 / 0.2 mm vias: inside JLCPCB's limits (0.09 mm track and space,
    # 0.1 mm pad to track, 0.15 mm via hole, 0.2 mm via hole to track) and at no extra cost (holes of
    # 0.2 mm cost more only with vias under 0.45 mm). The via ring (0.125 mm) plus 0.1 mm clearance
    # keeps every via hole 0.225 mm from other copper.
    ("Default", 0.1, 0.1, 0.45, 0.2, []),
    # battery-side power, all inside the regulator corner; local pours add the copper (D9)
    ("Power", 0.3, 0.127, 0.6, 0.3, ["VBAT_IN", "VBAT", "SW5", "+5V_REG"]),
    # supplies spread over the whole board; +5V also has the inner-layer pour
    ("Supply", 0.2, 0.1, 0.45, 0.2, ["+3V3", "+3V3_S", "+5V_F", "SW3", "+5V", "VBUS"]),
    # ground reaches the inner plane through a via at each pad; the router skips this class
    ("Ground", 0.3, 0.1, 0.45, 0.2, ["GND"]),
]


def write_project():
    classes = []
    for i, (name, track, clr, vdia, vdrill, _) in enumerate(NETCLASSES):
        classes.append({
            "name": name, "track_width": track, "clearance": clr, "via_diameter": vdia,
            "via_drill": vdrill, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "bus_width": 12, "wire_width": 6, "line_style": 0,
            "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647 if name == "Default" else i,
            "tuning_profile": "",
        })
    patterns = [{"netclass": name, "pattern": f"*{net}"} for name, *_, nets in NETCLASSES
                for net in nets]
    pro = {
        "board": {
            "design_settings": {
                "meta": {"version": 2},
                # JLCPCB 4-layer limits (docs/RESEARCH_LOG.md, [J1]): 0.09 mm trace and space,
                # 0.15 mm via hole, 0.25 mm via diameter; edge clearance is my own margin
                # PTH to track (0.28 mm) and SMD pad to pad (0.15 mm) are custom rules in
                # dronefc.kicad_dru; via hole to track and hole-to-hole are 0.2 mm, copper to a
                # routed edge 0.2 mm (0.25 here)
                "rules": {
                    "max_error": 0.005, "min_clearance": 0.09, "min_connection": 0.0,
                    "min_copper_edge_clearance": 0.25, "min_groove_width": 0.0,
                    "min_hole_clearance": 0.2, "min_hole_to_hole": 0.2,
                    "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1,
                    "min_resolved_spokes": 2, "min_silk_clearance": 0.0,
                    "min_text_height": 0.8, "min_text_thickness": 0.08,
                    "min_through_hole_diameter": 0.15, "min_track_width": 0.09,
                    "min_via_annular_width": 0.05, "min_via_diameter": 0.25,
                    "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True,
                },
                "track_widths": [0.0, 0.1, 0.25, 0.4, 0.8],
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0},
                                   {"diameter": 0.45, "drill": 0.2}],
                "drc_exclusions": [],
            }
        },
        "net_settings": {"classes": classes, "meta": {"version": 5},
                         "netclass_patterns": patterns, "netclass_assignments": None,
                         "net_colors": None},
        "meta": {"filename": "dronefc.kicad_pro", "version": 3},
    }
    path = KICAD_DIR / "dronefc.kicad_pro"
    if path.exists():   # keep anything KiCad itself added (schematic settings, sheets)
        old = json.loads(path.read_text(encoding="utf-8"))
        old.update({k: v for k, v in pro.items() if k != "board"})
        old.setdefault("board", {}).setdefault("design_settings", {}).update(
            pro["board"]["design_settings"])
        pro = old
    path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")
    (KICAD_DIR / "dronefc.kicad_dru").write_text(DRU, encoding="utf-8")


# custom rules for JLCPCB limits that KiCad's board setup has no single field for
DRU = """(version 1)
(rule "JLCPCB: plated through-hole to track 0.28 mm"
  (constraint hole_clearance (min 0.28mm))
  (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'"))
(rule "JLCPCB: SMD pads on different nets 0.15 mm apart"
  (constraint clearance (min 0.15mm))
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Pad_Type == 'SMD' && B.Pad_Type == 'SMD' && A.Net != B.Net"))
"""


# JLCPCB JLC04161H-7628 (docs/RESEARCH_LOG.md, [J10]): 35 um outer copper, 0.2104 mm 7628
# prepreg, 15.2 um inner copper, 1.065 mm core
STACKUP = """		(stackup
			(layer "F.SilkS" (type "Top Silk Screen"))
			(layer "F.Paste" (type "Top Solder Paste"))
			(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
			(layer "F.Cu" (type "copper") (thickness 0.035))
			(layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "7628"))
			(layer "In1.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4"))
			(layer "In2.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "7628"))
			(layer "B.Cu" (type "copper") (thickness 0.035))
			(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
			(layer "B.Paste" (type "Bottom Solder Paste"))
			(layer "B.SilkS" (type "Bottom Silk Screen"))
			(copper_finish "ENIG")
			(dielectric_constraints no)
		)
"""


def add_stackup(path: Path):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"\t\t\(stackup\n.*?\n\t\t\)\n", "", text, flags=re.S)
    text = text.replace("\t(setup\n", "\t(setup\n" + STACKUP, 1)
    path.write_text(text, encoding="utf-8")


# ----------------------------------------------------------------------------- geometry
def to_mm(v):
    return pcbnew.ToMM(v.x) - CX, pcbnew.ToMM(v.y) - CY


def at(x, y):
    return pcbnew.VECTOR2I(MM(CX + x), MM(CY + y))


def box(bb):
    x0, y0 = to_mm(bb.GetOrigin())
    return x0, y0, x0 + pcbnew.ToMM(bb.GetWidth()), y0 + pcbnew.ToMM(bb.GetHeight())


def courtyard(fp, side):
    cy = fp.GetCourtyard(pcbnew.F_CrtYd if side == "F" else pcbnew.B_CrtYd)
    return box(cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False))


def put(fp, side, x, y, rot):
    """Place a footprint: side F or B, centre position in board mm, rotation in degrees."""
    if (side == "B") != fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(at(x, y))


def cover(a, b, gap=0.0):
    """How far two boxes overlap (the smaller of the two directions); 0 when they do not."""
    return max(0.0, min(min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])) + gap)


def check_placement(fps):
    """Courtyards apart, inside the outline, clear of screw heads, pegs and label strips."""
    tol = 0.006   # footprints snap to 0.01 mm
    problems = []
    yards = {ref: (PLACE[ref][0], courtyard(fp, PLACE[ref][0])) for ref, fp in fps.items()}
    pegs = [(ref, box(p.GetBoundingBox())) for ref, fp in fps.items() for p in fp.Pads()
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)]
    refs = list(yards)
    for i, a in enumerate(refs):
        side, r = yards[a]
        lim = HALF + OVERHANG.get(a, 0.0) + tol if a in ON_EDGE else HALF - EDGE_KEEP
        if min(r[0], r[1]) < -lim or max(r[2], r[3]) > lim:
            problems.append(f"{a} is too close to the board edge")
        for hx in (-HOLE_XY, HOLE_XY):
            for hy in (-HOLE_XY, HOLE_XY):
                dx, dy = max(r[0] - hx, 0, hx - r[2]), max(r[1] - hy, 0, hy - r[3])
                if math.hypot(dx, dy) < HOLE_KEEP:
                    problems.append(f"{a} is under a screw head")
        problems += [f"{a} overlaps {b}" for b in refs[i + 1:]
                     if yards[b][0] == side and cover(r, yards[b][1]) > tol]
        problems += [f"{a} sits on a through-hole pin of {b}" for b, q in pegs
                     if b != a and PLACE[b][0] != side and cover(r, q, 0.25) > 0.25 + tol]
        if not a.startswith("TP"):
            problems += [f"{a} covers a label strip" for q in LABEL_STRIPS[side] if cover(r, q) > tol]
    return problems


# ----------------------------------------------------------------------------- build
def build():
    write_project()
    parts, pin_net = netlist()
    fitted = {ref for ref, p in parts.items() if p["footprint"]}
    if fitted != set(PLACE):
        raise SystemExit(f"layout.py and the schematic differ: {sorted(fitted ^ set(PLACE))}")
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_MIXED)
    board.GetDesignSettings().SetBoardThickness(MM(1.6))

    nets = {}
    for name in sorted(set(pin_net.values())):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni

    fps = {}
    for ref in sorted(fitted):
        p = parts[ref]
        fp = load_footprint(pcbnew, p["footprint"])
        fp.SetReference(ref)
        fp.SetValue(p["value"])
        fp.SetPath(pcbnew.KIID_PATH(p["path"]))
        fp.SetSheetname(p["sheet"].strip("/"))
        for key in ("LCSC", "MPN"):
            if p["fields"].get(key):
                fp.SetField(key, p["fields"][key])
                fp.GetField(key).SetVisible(False)
        for pad in fp.Pads():
            net = pin_net.get((ref, pad.GetNumber()))
            if net:
                pad.SetNet(nets[net])
        board.Add(fp)
        put(fp, *PLACE[ref])   # after Add: pcbnew crashes when it flips a loose footprint
        fps[ref] = fp

    problems = check_placement(fps)
    for line in problems:
        print("placement:", line)

    # mounting holes, outside the schematic
    for i, (hx, hy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)), start=1):
        h = load_footprint(pcbnew, "MountingHole:MountingHole_3.2mm_M3")
        h.SetReference(f"H{i}")
        h.SetValue("M3")
        h.SetBoardOnly(True)
        h.SetExcludedFromBOM(True)
        h.SetExcludedFromPosFiles(True)
        h.Reference().SetLayer(pcbnew.F_Fab)
        h.Value().SetVisible(False)
        board.Add(h)
        put(h, "F", hx * HOLE_XY, hy * HOLE_XY, 0)

    for i, (side, x, y) in enumerate(FIDUCIALS, start=1):
        f = load_footprint(pcbnew, "Fiducial:Fiducial_1mm_Mask2mm")
        f.SetReference(f"FID{i}")
        f.SetValue("Fiducial")
        f.SetBoardOnly(True)
        f.SetExcludedFromBOM(True)
        f.SetExcludedFromPosFiles(True)
        f.Reference().SetVisible(False)
        f.Value().SetVisible(False)
        board.Add(f)
        put(f, side, x, y, 0)

    tidy_text(fps)
    add_outline(board)
    add_copper(board, {short(n): ni for n, ni in nets.items()})
    PCB.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(PCB), board, True)
    add_stackup(PCB)
    write_report(fps)
    print(f"placed {len(fps)} parts, {len(problems)} placement problems; hand-drawn copper: "
          f"{len(PLANES)} planes, {len(POURS)} pours, {len(TRACKS)} traces, {len(VIAS)} vias")
    if problems:
        raise SystemExit(1)


def tidy_text(fps):
    """References go to the fabrication layer (assembly drawing); silkscreen keeps pad labels."""
    for ref, fp in fps.items():
        side = PLACE[ref][0]
        fp.Reference().SetLayer(pcbnew.F_Fab if side == "F" else pcbnew.B_Fab)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.5), MM(0.5)))
        fp.Reference().SetTextThickness(MM(0.08))
        fp.Reference().SetPosition(fp.GetPosition())
        fp.Value().SetVisible(False)
        for p in fp.Pads():
            if (ref in SOLID or (ref, p.GetNumber()) in SOLID_PADS) and p.GetNetname() == "GND":
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)


def add_outline(board):
    r, h = CORNER_R, HALF

    def seg(x0, y0, x1, y1):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(MM(CX + x0), MM(CY + y0)))
        s.SetEnd(pcbnew.VECTOR2I(MM(CX + x1), MM(CY + y1)))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)

    def arc(cx, cy, a0):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
               for a in (a0, a0 + 45, a0 + 90)]
        s.SetArcGeometry(*[pcbnew.VECTOR2I(MM(CX + x), MM(CY + y)) for x, y in pts])
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)

    seg(-h + r, -h, h - r, -h)
    seg(h, -h + r, h, h - r)
    seg(h - r, h, -h + r, h)
    seg(-h, h - r, -h, -h + r)
    arc(h - r, -h + r, 270)
    arc(h - r, h - r, 0)
    arc(-h + r, h - r, 90)
    arc(-h + r, -h + r, 180)


def zone(board, net, layer, outline, priority, solid, clearance):
    z = pcbnew.ZONE(board)
    z.SetLayer(board.GetLayerID(layer))
    z.SetNet(net)
    z.SetAssignedPriority(priority)
    z.SetMinThickness(MM(0.15))
    z.SetLocalClearance(MM(clearance))
    z.SetThermalReliefGap(MM(0.2))
    z.SetThermalReliefSpokeWidth(MM(0.25))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    if solid:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    # corners added through the zone itself: SetOutline() takes ownership of a
    # polygon that Python later frees, and Outline() can return a raw pointer
    for x, y in outline:
        z.AppendCorner(at(x, y), -1)
    board.Add(z)
    return z


def add_via(board, net, x, y, diameter, drill):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(at(x, y))
    v.SetWidth(MM(diameter))
    v.SetDrill(MM(drill))
    v.SetNet(net)
    board.Add(v)


def add_track(board, net, layer, width, a, b):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(at(*a))
    t.SetEnd(at(*b))
    t.SetWidth(MM(width))
    t.SetLayer(board.GetLayerID(layer))
    t.SetNet(net)
    board.Add(t)


def add_copper(board, nets):
    for net, layer, priority, outline in PLANES:
        zone(board, nets[net], layer, outline, priority, solid=False, clearance=0.127)
    for net, layer, outline in POURS:
        zone(board, nets[net], layer, outline, 10, solid=True, clearance=0.15)
    for net, x, y, (diameter, drill) in VIAS:
        add_via(board, nets[net], x, y, diameter, drill)
    for net, layer, width, points in TRACKS:
        for a, b in zip(points, points[1:], strict=False):
            add_track(board, nets[net], layer, width, a, b)


def write_report(fps):
    """Where the parts that depend on a short connection ended up."""
    pairs = [("Y1", "1", "U7", "12"), ("Y1", "3", "U7", "13"), ("C32", "1", "Y1", "1"),
             ("C33", "1", "Y1", "3"), ("C3", "1", "U2", "13"), ("C4", "1", "U2", "4"),
             ("C6", "1", "U2", "3"), ("L1", "1", "U2", "8"), ("C12", "1", "U4", "4"),
             ("L2", "1", "U4", "3"), ("C24", "1", "U7", "75"), ("C23", "1", "U7", "50"),
             ("C22", "1", "U7", "27"), ("C25", "1", "U7", "100"), ("C21", "1", "U7", "11"),
             ("C26", "1", "U7", "6"), ("C28", "1", "U7", "20"), ("C27", "1", "U7", "21"),
             ("C29", "1", "U7", "48"), ("C30", "1", "U7", "73"), ("C35", "1", "U8", "5"),
             ("C34", "1", "U8", "8"), ("C36", "1", "U9", "3"), ("C37", "1", "U9", "11"),
             ("C38", "1", "U10", "8"), ("C39", "1", "U10", "2"), ("C41", "1", "J2", "4")]

    def pad(ref, num):
        return to_mm(next(p for p in fps[ref].Pads() if p.GetNumber() == num).GetPosition())

    count = {s: sum(v[0] == s for v in PLACE.values()) for s in "FB"}
    lines = ["# Placement", "", "Generated by `hardware/gen/build_board.py` from the positions in "
             "`hardware/gen/layout.py`.", "", f"- Top side: {count['F']} parts",
             f"- Bottom side: {count['B']} parts", "",
             "Straight-line distance between the pads that must be close:", "",
             "| From | To | Distance (mm) | Sides |", "| --- | --- | --- | --- |"]
    for a, pa, b, pb in pairs:
        d = math.dist(pad(a, pa), pad(b, pb))
        sides = "same" if PLACE[a][0] == PLACE[b][0] else "opposite, joined by vias"
        lines.append(f"| {a} pin {pa} | {b} pin {pb} | {d:.2f} | {sides} |")
    out = ROOT / "reports" / "hardware" / "placement.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
