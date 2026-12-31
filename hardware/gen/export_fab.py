"""Write the files a board house needs: Gerbers, drill files, bill of materials and part positions.

Output in hardware/fab/: gerbers/ and the same files zipped, bom_jlcpcb.csv, positions_jlcpcb.csv.

JLCPCB turns parts by the drawings in its own library (EasyEDA), which do not always start at the
same angle as KiCad's footprints. The script compares the pad positions of both drawings, part by
part, and corrects each angle. The drawings are fetched once by part number into .cache/easyeda/.
Always look at the 3D preview in the order form before paying: it is the last check.

Run with KiCad's Python, from the repo root, after make_board.sh:
    "%LOCALAPPDATA%/Programs/KiCad/10.0/bin/python.exe" hardware/gen/export_fab.py
"""

from __future__ import annotations

import csv
import math
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pcbnew  # noqa: E402
from board_common import PCB, ROOT, kicad_cli  # noqa: E402
from build_board import CX, CY  # noqa: E402
from circuit import PARTS  # noqa: E402

FAB = ROOT / "hardware" / "fab"
EASYEDA = ROOT / ".cache" / "easyeda"
COPPER = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
OTHER = ["F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "Edge.Cuts"]


def cli(*args):
    subprocess.run([kicad_cli(), "pcb", *args, str(PCB)], check=True, capture_output=True)


def gerbers():
    out = FAB / "gerbers"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cli("export", "gerbers", "--layers", ",".join(COPPER + OTHER), "--subtract-soldermask",
        "--output", f"{out}/")
    cli("export", "drill", "--excellon-separate-th", "--output", f"{out}/")
    for job in out.glob("*.gbrjob"):
        job.unlink()                 # KiCad's own summary; the board house does not read it
    with zipfile.ZipFile(FAB / "dronefc_gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.iterdir()):
            z.write(f, f.name)
    return sorted(f.name for f in out.iterdir())


def easyeda_pads(lcsc):
    """Pad centres of JLCPCB's own drawing, by pad number."""
    folder = EASYEDA / lcsc
    if not list(folder.glob("**/*.kicad_mod")):
        folder.mkdir(parents=True, exist_ok=True)
        time.sleep(8)                # the service refuses quick series of requests
        subprocess.run(["uv", "run", "easyeda2kicad", "--footprint", "--lcsc_id", lcsc,
                        "--output", str(folder / "part")], capture_output=True)
    found = list(folder.glob("**/*.kicad_mod"))
    if not found:
        return None
    text = found[0].read_text(encoding="utf-8")
    pads = {}
    for num, x, y in re.findall(r'\(pad "?([^\s"]*)"? .*?\(at (\S+) ([^\s)]+)', text, flags=re.S):
        pads.setdefault(num, []).append((float(x), float(y)))
    return pads


def turned(p, deg):
    """Rotate counter-clockwise as seen on screen (y points down)."""
    a = math.radians(deg)
    return p[0] * math.cos(a) + p[1] * math.sin(a), -p[0] * math.sin(a) + p[1] * math.cos(a)


def correction(ours, theirs):
    """Angle from JLCPCB's drawing to KiCad's, worst pad mismatch in mm, and where the origin of
    JLCPCB's drawing falls in KiCad's. Pads the two drawings number differently are left out."""
    shared = [n for n in ours if n and n in theirs and len(ours[n]) == len(theirs[n]) == 1]
    while True:
        a = [ours[n][0] for n in shared]
        best = None
        for deg in (0, 90, 180, 270):
            b = [turned(theirs[n][0], deg) for n in shared]
            shift = [sum(p[i] - q[i] for p, q in zip(a, b, strict=True)) / len(a) for i in (0, 1)]
            miss = [math.dist(p, (q[0] + shift[0], q[1] + shift[1])) for p, q in zip(a, b, strict=True)]
            if best is None or max(miss) < best[1]:
                best = (deg, max(miss), shift, shared[miss.index(max(miss))])
        if best[1] < 0.35 or len(shared) <= 4:
            return best[:3]
        shared.remove(best[3])


def positions(board):
    parts = {p.ref: p for p in PARTS}
    known, rows, notes = {}, [], []
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        part = parts.get(ref)
        if part is None or not part.lcsc or part.dnp:
            continue
        if part.lcsc not in known:
            ours = {}
            back = fp.GetOrientationDegrees()
            x0, y0 = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
            for p in fp.Pads():
                x, y = pcbnew.ToMM(p.GetPosition().x) - x0, pcbnew.ToMM(p.GetPosition().y) - y0
                x, y = turned((x, y), -back)
                if fp.IsFlipped():
                    y = -y           # as drawn in the library, seen from its own side
                ours.setdefault(p.GetNumber(), []).append((x, y))
            theirs = easyeda_pads(part.lcsc)
            if theirs is None:
                notes.append(f"{ref} ({part.lcsc}): no drawing, angle not corrected")
            known[part.lcsc] = correction(ours, theirs) if theirs else (0, 0.0, None)
            if known[part.lcsc][1] > 0.35:
                notes.append(f"{ref} ({part.lcsc}): pads differ by {known[part.lcsc][1]:.2f} mm")
        turn, _, origin = known[part.lcsc]
        # the bottom side is counted as seen from below, starting from the opposite direction
        angle = (180 - fp.GetOrientationDegrees()) if fp.IsFlipped() else fp.GetOrientationDegrees()
        x, y = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
        if origin:                   # the point JLCPCB's drawing is placed by
            dx, dy = turned((origin[0], -origin[1] if fp.IsFlipped() else origin[1]),
                            fp.GetOrientationDegrees())
            x, y = x + dx, y + dy
        rows.append([ref, part.value, fp.GetFPIDAsString().split(":")[-1],
                     f"{x:.4f}mm", f"{-y:.4f}mm",
                     f"{(angle + turn) % 360:.0f}", "Bottom" if fp.IsFlipped() else "Top"])
    return rows, notes, {k: v[0] for k, v in known.items() if v[0]}


def main():
    FAB.mkdir(parents=True, exist_ok=True)
    names = gerbers()
    print(f"{len(names)} Gerber and drill files:", ", ".join(names))
    board = pcbnew.LoadBoard(str(PCB))
    rows, notes, turns = positions(board)
    with open(FAB / "positions_jlcpcb.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
        w.writerows(rows)
    shutil.copyfile(ROOT / "reports" / "hardware" / "bom.csv", FAB / "bom_jlcpcb.csv")
    with open(FAB / "bom_jlcpcb.csv", encoding="utf-8") as f:
        listed = {r.strip() for row in csv.DictReader(f) for r in row["Designator"].split(",")}
    placed = {r[0] for r in rows}
    print(f"{len(rows)} parts placed; in the parts list but not placed: {sorted(listed - placed) or 'none'};"
          f" placed but not listed: {sorted(placed - listed) or 'none'}")
    print("angle corrections:", turns)
    print("check by eye:", "; ".join(notes) or "none")
    assert abs(CX - 100) < 1e-9 and abs(CY - 100) < 1e-9


if __name__ == "__main__":
    main()
