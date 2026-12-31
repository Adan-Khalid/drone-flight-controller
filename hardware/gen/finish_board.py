"""Finish the routed board: ground pours, stitching vias, silkscreen labels, zone fill.

- A ground pour on each outer layer, joined to the inner ground plane by stitching vias.
- Copper-free circles for the screw heads.
- Silkscreen: a name next to every wire pad and connector, the board name, and an arrow to the front.

Run with KiCad's Python, from the repo root:
    "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" hardware/gen/finish_board.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pcbnew  # noqa: E402
from board_common import PCB  # noqa: E402
from build_board import MM, add_via, at, box, to_mm, zone  # noqa: E402
from copper import FULL, KEEPOUTS, PLANES, POURS, STD  # noqa: E402
from layout import ARROW, HALF, HOLE_XY, LABELS, PLACE, SOUTH_PADS  # noqa: E402

TEXT_H = 0.8            # silkscreen text height (the board's minimum rule)
TEXT_W = 0.65
TEXT_T = 0.15
SCREW_R = 3.25          # copper-free radius around each screw on the outer layers
STITCH_PITCH = 3.0      # spacing of the stitching grid
STITCH_CLR = 0.2        # stitching vias stay this far from other copper



# ----------------------------------------------------------------------------- stitching
def pt_seg(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    q = vx * vx + vy * vy
    t = 0.0 if q == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / q))
    return math.dist(p, (a[0] + t * vx, a[1] + t * vy))


def pt_box(p, r):
    return math.hypot(max(r[0] - p[0], 0.0, p[0] - r[2]), max(r[1] - p[1], 0.0, p[1] - r[3]))


def inside(p, outline):
    hit = False
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1], strict=True):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def stitch(board):
    """Ground vias on a regular grid, wherever a via is clear of everything on all four layers."""
    pads = [(box(p.GetBoundingBox()), p.GetNetname()) for p in board.GetPads()]
    holes = [(to_mm(p.GetPosition()), pcbnew.ToMM(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2)
             for p in board.GetPads() if p.GetDrillSize().x]
    tracks, vias = [], []
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.append((to_mm(t.GetPosition()), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2))
        else:
            tracks.append((to_mm(t.GetStart()), to_mm(t.GetEnd()), pcbnew.ToMM(t.GetWidth()) / 2,
                           t.GetNetname()))
    pours = [o for net, _, o in POURS if net != "GND"]
    keep = [r for _, *r in KEEPOUTS]
    keep += [box(z.GetBoundingBox()) for fp in board.GetFootprints() for z in fp.Zones()]
    borders = [o for net, _, _, o in PLANES if net == "+3V3"]
    r, drill = STD[0] / 2, STD[1]
    net = board.FindNet("GND")
    count = 0

    def free(p):
        if max(abs(p[0]), abs(p[1])) > HALF - 0.3 - r:
            return False
        if min(math.dist(p, (sx * HOLE_XY, sy * HOLE_XY)) for sx in (-1, 1) for sy in (-1, 1)) < 3.6:
            return False
        if any(pt_box(p, q) < r + (0.05 if n == "GND" else STITCH_CLR) for q, n in pads):
            return False
        if any(math.dist(p, c) < q + drill / 2 + 0.25 for c, q in holes):
            return False
        if any(math.dist(p, c) < q + r + STITCH_CLR for c, q in vias):
            return False
        if any(pt_seg(p, a, b) < w + r + STITCH_CLR for a, b, w, n in tracks if n != "GND"):
            return False
        if any(pt_box(p, q) < r for q in keep):
            return False
        for o in pours + borders:
            near = min(pt_seg(p, a, b) for a, b in zip(o, o[1:] + o[:1], strict=True))
            if near < r + STITCH_CLR or (o in pours and inside(p, o)):
                return False
        return True

    steps = int(HALF / STITCH_PITCH)
    offsets = sorted(((i * 0.2, j * 0.2) for i in range(-6, 7) for j in range(-6, 7)),
                     key=lambda d: math.hypot(*d))
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            for dx, dy in offsets:
                p = (round(i * STITCH_PITCH + dx, 3), round(j * STITCH_PITCH + dy, 3))
                if free(p):
                    add_via(board, net, *p, *STD)
                    vias.append((p, r))
                    count += 1
                    break
    return count


# ----------------------------------------------------------------------------- silkscreen
def add_text(board, side, text, x, y, angle=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(pcbnew.F_SilkS if side == "F" else pcbnew.B_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(TEXT_W), MM(TEXT_H)))
    t.SetTextThickness(MM(TEXT_T))
    t.SetPosition(at(x, y))
    t.SetMirrored(side == "B")
    t.SetTextAngleDegrees(angle)
    board.Add(t)


def add_line(board, a, b):
    s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(pcbnew.F_SilkS)
    s.SetStart(at(*a))
    s.SetEnd(at(*b))
    s.SetWidth(MM(0.2))
    board.Add(s)


def add_labels(board):
    for side, text, x, y, *angle in LABELS:
        add_text(board, side, text, x, y, *angle)
    names = {fp.GetReference(): fp.GetValue() for fp in board.GetFootprints()}
    for ref in SOUTH_PADS:                       # wire pads: the name right above each one
        side, x, y, _ = PLACE[ref]
        add_text(board, side, names[ref], x, y - 1.45)
    x, tail, tip = ARROW
    add_line(board, (x, tail), (x, tip))
    for dx in (-0.7, 0.7):
        add_line(board, (x, tip), (x + dx, tip + 0.9))


def screw_areas(board):
    """No copper on the outer layers where the screw heads and grommets press on the board."""
    layers = pcbnew.LSET()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        layers.AddLayer(layer)
    for sx in (-1, 1):
        for sy in (-1, 1):
            z = pcbnew.ZONE(board)
            z.SetIsRuleArea(True)
            z.SetDoNotAllowZoneFills(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
            z.SetLayerSet(layers)
            for k in range(48):
                a = 2 * math.pi * k / 48
                z.AppendCorner(at(sx * HOLE_XY + SCREW_R * math.cos(a),
                                  sy * HOLE_XY + SCREW_R * math.sin(a)), -1)
            board.Add(z)


def main():
    board = pcbnew.LoadBoard(str(PCB))
    add_labels(board)
    screw_areas(board)
    gnd = board.FindNet("GND")
    for layer in ("F.Cu", "B.Cu"):
        zone(board, gnd, layer, FULL, 0, solid=False, clearance=0.15)
    print(f"stitching vias: {stitch(board)}")
    pcbnew.SaveBoard(str(PCB), board, True)
    # fill from a fresh load: filling in the session that added the zones can crash pcbnew
    fresh = pcbnew.LoadBoard(str(PCB))
    pcbnew.ZONE_FILLER(fresh).Fill(fresh.Zones())
    pcbnew.SaveBoard(str(PCB), fresh, True)


if __name__ == "__main__":
    main()
