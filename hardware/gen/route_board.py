"""Route every net that has no hand-drawn copper, and save the board.

Steps:
1. Read the pads, hand-drawn copper and keepouts of the board made by build_board.py.
2. Write them as a text problem for hardware/gen/router.cpp, with a track width and clearance for
   each net (WIDTHS below), and run it. Supply and ground pins finish at a via into their plane.
3. Put the resulting traces and vias on the board.

Run with KiCad's Python, from the repo root:
    "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" hardware/gen/route_board.py [rounds]
The router is compiled with g++ (or the compiler named in CXX) into .cache/tools/ when needed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pcbnew  # noqa: E402
from board_common import PCB, ROOT, short  # noqa: E402
from build_board import CX, CY, add_track, add_via, box, to_mm  # noqa: E402
from copper import ISLAND, KEEPOUTS, PLANES, POURS, STD  # noqa: E402
from layout import HALF, HOLE_XY  # noqa: E402

WORK = ROOT / ".cache" / "route"
SOURCE = HERE / "router.cpp"
ROUTER = ROOT / ".cache" / "tools" / ("router.exe" if os.name == "nt" else "router")
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]

GRID = 0.05
VIA_COST = 16                       # one via costs as much as 0.8 mm of track
LAYER_COST = [1, 1e9, 2.2, 1]       # ground plane: no tracks; power plane: only when it pays
EDGE = 0.3                          # copper to the board edge (JLCPCB: 0.2 mm)

# track width and clearance choices per net, preferred first; narrower ones cost 35 % more each.
# 0.15 mm carries 0.6 A and 0.5 mm 1.4 A on an outer layer at 10 degC rise (reports/design_calcs.md)
SIGNAL = [(0.15, 0.1), (0.1, 0.1)]
SUPPLY = [(0.3, 0.1), (0.2, 0.1), (0.15, 0.1)]
WIDTHS = {
    "GND": SUPPLY, "+3V3": SUPPLY,
    "+5V": [(0.5, 0.1), (0.3, 0.1), (0.2, 0.1)],
    "VBUS": [(0.5, 0.1), (0.25, 0.1)],
    "+5V_F": [(0.3, 0.1), (0.2, 0.1)],
    "+3V3_S": [(0.2, 0.1), (0.15, 0.1)],
    # battery side (up to 26.7 V, clamped at 48.4 V): more clearance
    "VBAT": [(0.2, 0.15)], "VBAT_IN": [(0.3, 0.15), (0.2, 0.15)], "U1_VCAP": [(0.2, 0.15)],
    "+5V_REG": [(0.2, 0.13), (0.15, 0.13)],
}
# routed first in every round: supplies to the switch, sensor buses, card
WEIGHTS = {"VBUS": 9, "IMU1": 8, "IMU2": 8, "SD_": 7, "+5V": 6, "+3V3_S": 5, "GND": 1, "+3V3": 1}


# these stay over one plane on the bottom layer: no crossing of the gap around the 3.3 V copper
FAST = ("IMU1", "IMU2", "SD_")


def weight(name):
    return next((w for key, w in WEIGHTS.items() if name.startswith(key)), 4)


def compile_router():
    if ROUTER.exists() and ROUTER.stat().st_mtime > SOURCE.stat().st_mtime:
        return
    ROUTER.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([os.environ.get("CXX", "g++"), "-O3", "-std=c++17", "-static", "-o", str(ROUTER), str(SOURCE)],
                   check=True)


def nums(*values):
    return " ".join(f"{v:.4f}" for v in values)


def problem(board):
    """The routing problem as text, and the net object behind each net number."""
    names = sorted({p.GetNetname() for p in board.GetPads()
                    if p.GetNetname() and not p.GetNetname().startswith("unconnected-")})
    number = {name: i for i, name in enumerate(names, start=1)}
    by_short = {short(name): i for name, i in number.items()}
    kinds = []
    for name in names:
        for t in WIDTHS.get(short(name), SIGNAL):
            if t not in kinds:
                kinds.append(t)
    plane_layer = {net: LAYERS.index(layer) for net, layer, _, _ in PLANES}
    out = [f"grid {GRID} {HALF}", f"via {STD[0]} {STD[1]} {VIA_COST} 0.1 0.15",
           "cost " + " ".join(str(c) for c in LAYER_COST)]
    out += [f"type {w} {c}" for w, c in kinds]
    for name in names:
        s = short(name)
        use = WIDTHS.get(s, SIGNAL)
        out.append(f"net {s} {plane_layer.get(s, -1)} {weight(s)} "
                   f"{int(s.startswith(FAST))} {len(use)} "
                   + " ".join(str(kinds.index(t)) for t in use))
    for net, _, _, outline in PLANES:
        out.append(f"plane {by_short[net]} " + nums(*(v for p in outline for v in p)))

    for a, b in zip(ISLAND, ISLAND[1:] + ISLAND[:1], strict=True):
        out.append(f"fence {LAYERS.index('B.Cu')} 0.15 {nums(*a, *b)}")

    def clearance(name):
        return max(c for _, c in WIDTHS.get(short(name), SIGNAL))

    # pads; a rectangle around each one is exact enough and always on the safe side
    for p in board.GetPads():
        mask = sum(1 << i for i, layer in enumerate(LAYERS) if p.IsOnLayer(board.GetLayerID(layer)))
        x, y = to_mm(p.GetPosition())
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            r = pcbnew.ToMM(p.GetDrillSize().x) / 2
            keep = 1.7 if r > 1 else 0.21      # screw heads: 1.6 mm hole plus 1.7 mm
            out.append(f"C 0 9 8 {nums(keep, x, y, r)}")
            out.append(f"C 0 6 8 {nums(0.3 if r > 1 else 0.21, x, y, r)}")
            continue
        if not mask:
            continue                           # paste-only pads
        n = number.get(p.GetNetname(), 0)
        clr = clearance(p.GetNetname()) if n else 0.1
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            drill = pcbnew.ToMM(min(p.GetDrillSize().x, p.GetDrillSize().y))
            out.append(f"R {n} 15 2 {nums(clr, *box(p.GetBoundingBox()), drill)}")
        else:
            out.append(f"R {n} {mask} 1 {nums(clr, *box(p.GetBoundingBox()))}")
    for t in board.GetTracks():
        n = number[t.GetNetname()]
        clr = clearance(t.GetNetname())
        if t.GetClass() == "PCB_VIA":
            x, y = to_mm(t.GetPosition())
            r = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
            out.append(f"C {n} 15 4 {nums(clr, x, y, r, pcbnew.ToMM(t.GetDrillValue()))}")
        else:
            mask = 1 << LAYERS.index(board.GetLayerName(t.GetLayer()))
            out.append(f"S {n} {mask} 0 {nums(clr, *to_mm(t.GetStart()), *to_mm(t.GetEnd()), pcbnew.ToMM(t.GetWidth()))}")
    for net, layer, outline in POURS:
        out.append(f"P {by_short[net]} {1 << LAYERS.index(layer)} 0 "
                   + nums(0.15, *(v for p in outline for v in p)))
    for layer, *r in KEEPOUTS:
        out.append(f"R 0 {1 << LAYERS.index(layer)} 8 {nums(0, *r)}")
    for fp in board.GetFootprints():           # keepouts inside footprints (card socket, BMI088)
        for z in fp.Zones():
            mask = sum(1 << i for i, layer in enumerate(LAYERS)
                       if z.IsOnLayer(board.GetLayerID(layer)))
            out.append(f"R 0 {mask} 8 {nums(0.05, *box(z.GetBoundingBox()))}")
    e = HALF - EDGE
    for r in ((-HALF, -HALF, HALF, -e), (-HALF, e, HALF, HALF), (-HALF, -HALF, -e, HALF),
              (e, -HALF, HALF, HALF)):
        out.append(f"R 0 15 8 {nums(0, *r)}")
    corner = HALF - 2.0                        # rounded corners lie inside the screw areas
    assert corner < HOLE_XY + 3.3
    return "\n".join(out) + "\n", {i: name for name, i in number.items()}


def route(rounds):
    compile_router()
    WORK.mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(PCB))
    text, name_of = problem(board)
    src, dst = WORK / "problem.txt", WORK / "result.txt"
    src.write_text(text, encoding="utf-8")
    t0 = time.time()
    subprocess.run([str(ROUTER), str(src), str(dst), str(rounds)], check=True)
    print(f"routed in {time.time() - t0:.0f} s")
    nets = {i: board.FindNet(name) for i, name in name_of.items()}
    tracks = vias = 0
    for line in dst.read_text(encoding="utf-8").splitlines():
        kind, *v = line.split()
        if kind == "OPEN":
            print("not completed:", *v)
        elif kind == "V":
            add_via(board, nets[int(v[0])], float(v[1]), float(v[2]), *STD)
            vias += 1
        else:
            x = [float(k) for k in v[2:]]
            add_track(board, nets[int(v[0])], LAYERS[int(v[1])], x[0], (x[1], x[2]), (x[3], x[4]))
            tracks += 1
    pcbnew.SaveBoard(str(PCB), board, True)
    print(f"added {tracks} track segments and {vias} vias (board centre at {CX}, {CY})")


if __name__ == "__main__":
    route(int(sys.argv[1]) if len(sys.argv) > 1 else 120)
