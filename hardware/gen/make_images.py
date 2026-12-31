"""Draw the board pictures in assets/ and docs/schematic.pdf from the KiCad files.

Run from the repo root: uv run python hardware/gen/make_images.py
With --schematic it draws only the schematic, with --pinout only the pinout picture.
Needs KiCad 10 (kicad-cli) and takes a few minutes. The renders are KiCad's 3D view, not photos.
"""

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import circuit
import pypdfium2 as pdfium
from layout import SOUTH_PADS
from PIL import Image, ImageDraw, ImageFont
from sexp import find, find_all, parse

BOARD = "hardware/kicad/dronefc.kicad_pcb"
SCHEMATIC = "hardware/kicad/dronefc.kicad_sch"
ASSETS = Path("assets")
TMP = Path(".cache/images")
INK, PAPER = (30, 34, 40), (255, 255, 255)
LAYERS = [("F.Cu", "Top: parts and signals"), ("In1.Cu", "Inner 1: ground"),
          ("In2.Cu", "Inner 2: 5 V and 3.3 V"), ("B.Cu", "Bottom: sensors and signals")]


def kicad_cli():
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/bin/kicad-cli.exe"
    return shutil.which("kicad-cli") or str(local)


def font(size):
    import matplotlib

    name = Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
    return ImageFont.truetype(str(name), size)


def render(name, *options, size=(1600, 1600)):
    out = TMP / f"{name}.png"
    subprocess.run([kicad_cli(), "pcb", "render", "--quality", "high", "--background", "transparent",
                    "--width", str(size[0]), "--height", str(size[1]), *options, "-o", str(out), BOARD],
                   check=True, capture_output=True)
    image = Image.open(out).convert("RGBA")
    return image.crop(image.getbbox())


def copper(layer):
    """One copper layer, cut out of the sheet around the board (centre 100, 100, side 36 mm)."""
    out = TMP / f"{layer}.pdf"
    subprocess.run([kicad_cli(), "pcb", "export", "pdf", "--mode-single", "--exclude-value",
                    "-l", f"{layer},Edge.Cuts", "-o", str(out), BOARD], check=True, capture_output=True)
    scale = 9.0
    page = pdfium.PdfDocument(out)[0].render(scale=scale).to_pil().convert("RGB")
    k = scale * 72 / 25.4
    return page.crop(tuple(int(v * k) for v in (81.5, 81.5, 118.5, 118.5)))


def schematic():
    """All sheets as docs/schematic.pdf, and the power sheet (page 2) as a picture."""
    out = Path("docs/schematic.pdf")
    subprocess.run([kicad_cli(), "sch", "export", "pdf", "-o", str(out), SCHEMATIC], check=True, capture_output=True)
    page = pdfium.PdfDocument(out)[1].render(scale=2.4).to_pil()
    w, h = page.size                 # without the empty right and lower part of the sheet
    page.crop((int(0.04 * w), int(0.06 * h), int(0.915 * w), int(0.84 * h))).save(
        ASSETS / "schematic_power.png", optimize=True)


# what each net means to the person holding the soldering iron
NET_TEXT = {
    "VBAT_IN": "battery +", "GND": "GND", "+5V": "5 V", "+3V3": "3.3 V", "ESC_CUR": "current sense in",
    "ESC_TLM": "ESC telemetry in", "M1_OUT": "motor 1", "M2_OUT": "motor 2", "M3_OUT": "motor 3",
    "M4_OUT": "motor 4", "TEL1_TX": "TX", "TEL1_RX": "RX", "TEL1_CTS": "CTS", "TEL1_RTS": "RTS",
    "GPS1_TX": "TX", "GPS1_RX": "RX", "I2C1_SCL": "SCL", "I2C1_SDA": "SDA", "SWDIO": "DIO",
    "SWCLK": "CLK", "RC_TX": "receiver TX7", "RC_RX": "receiver RX7", "TEL2_TX": "telemetry 2 TX2",
    "TEL2_RX": "telemetry 2 RX2", "GPS2_TX": "GPS 2 TX4", "GPS2_RX": "GPS 2 RX4",
    "LED_OUT": "LED strip",
}


def pad_places():
    """{(part, pad): (x, y)} in millimetres from the board centre, read from the board file."""
    places = {}
    for fp in find_all(parse(Path(BOARD).read_text(encoding="utf-8")), "footprint"):
        ref = next(p[2] for p in find_all(fp, "property") if p[1] == "Reference")
        fx, fy, *turn = (float(v) for v in find(fp, "at")[1:])
        a = math.radians(turn[0] if turn else 0)
        for pad in find_all(fp, "pad"):
            px, py = (float(v) for v in find(pad, "at")[1:3])
            places[ref, pad[1]] = (fx - 100 + px * math.cos(a) + py * math.sin(a),
                                   fy - 100 - px * math.sin(a) + py * math.cos(a))
    return places


def board_picture(side):
    """A render without its shadow, and its extent in millimetres from the board centre.

    The scale comes from a row below the connectors, where the board is exactly 36 mm wide.
    """
    image = Image.open(ASSETS / f"board_{side}.png").convert("RGBA")
    solid = image.getchannel("A").point(lambda a: 255 if a > 250 else 0)
    image.putalpha(solid)
    base = solid.getbbox()[3]
    row = int(base * 0.84)
    left, _, right, _ = solid.crop((0, row, image.width, row + 1)).getbbox()
    k = 36 / (right - left)
    x0, y1 = -18 - left * k, 18 + (image.height - base) * k
    return image, (x0, x0 + image.width * k, y1, y1 - image.height * k)


def pinout():
    """assets/pinout.png: the two board renders with every connector pin and wire pad named."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.style.use("assets/style.mplstyle")
    places = pad_places()
    net = {(p.ref, n): name for p in circuit.PARTS for n, name in p.conn.items()}
    fig, axes = plt.subplots(1, 2, figsize=(14, 7.6))
    line = dict(arrowstyle="-", color="#0072B2", lw=0.8)

    def name(ax, ref, pad, direction, reach=20.5, mirror=1):
        x, y = places[ref, pad]
        x *= mirror
        up = direction in "NS"
        end = {"N": (x, -reach), "S": (x, reach), "E": (reach, y), "W": (-reach, y)}[direction]
        ax.annotate(NET_TEXT[net[ref, pad]], xy=(x, y), xytext=end, arrowprops=line, fontsize=8.5,
                    rotation=90 if up else 0,
                    ha="center" if up else ("left" if direction == "E" else "right"),
                    va={"N": "bottom", "S": "top"}.get(direction, "center"))

    top, bottom = axes
    for ax, side, title in ((top, "top", "Top"), (bottom, "bottom", "Bottom (turned over)")):
        image, extent = board_picture(side)
        ax.imshow(image, extent=extent)
        ax.set(xlim=(-29, 29), ylim=(33, -27))
        ax.set_title(title)
        ax.axis("off")
    for i in range(1, 7):
        name(top, "J6", str(i), "N")
        name(top, "J5", str(i), "E")
    for i in range(1, 9):
        name(top, "J1", str(i), "S")
    for ref in ("TP7", "TP8"):
        name(top, ref, "1", "W")
    for ref in SOUTH_PADS:
        name(bottom, ref, "1", "S", mirror=-1)
    for x, y, text in ((-5.75, -25.3, "GPS1"), (25.4, 2.0, "TELEM1"), (-3.7, 32.2, "ESC"),
                       (6.4, -19.8, "USB-C")):
        top.text(x, y, text, ha="center", va="center", fontsize=10, fontweight="bold",
                 rotation=90 if text == "TELEM1" else 0)
    bottom.text(-19.2, -1.6, "microSD", ha="center", va="center", fontsize=10, fontweight="bold",
                rotation=90)
    fig.tight_layout()
    fig.savefig(ASSETS / "pinout.png", dpi=110)
    plt.close(fig)


def main():
    if "--pinout" in sys.argv:
        return pinout()
    schematic()
    if "--schematic" in sys.argv:
        return
    TMP.mkdir(parents=True, exist_ok=True)
    for side in ("top", "bottom"):
        image = render(side, "--side", side, "--zoom", "0.88")
        image.thumbnail((1200, 1200), Image.LANCZOS)
        image.save(ASSETS / f"board_{side}.png", optimize=True)

    size, gap, head = 900, 40, 64
    sheet = Image.new("RGB", (2 * size + 3 * gap, 2 * (size + head) + gap), PAPER)
    draw = ImageDraw.Draw(sheet)
    for i, (layer, title) in enumerate(LAYERS):
        x, y = gap + i % 2 * (size + gap), i // 2 * (size + head)
        draw.text((x, y + 14), title, fill=INK, font=font(34))
        sheet.paste(copper(layer).resize((size, size), Image.LANCZOS), (x, y + head))
    sheet.save(ASSETS / "copper_layers.png", optimize=True)

    card = Image.new("RGB", (1280, 640), (18, 22, 27))
    angled = render("angled", "--side", "top", "--rotate", "-40,0,25", "--perspective",
                    "--zoom", "0.64", size=(1800, 1400))
    hero = angled.copy()
    hero.thumbnail((1300, 1000), Image.LANCZOS)
    hero.save(ASSETS / "board_angled.png", optimize=True)
    angled.thumbnail((760, 580), Image.LANCZOS)
    card.paste(angled, (1280 - angled.width - 30, (640 - angled.height) // 2), angled)
    draw = ImageDraw.Draw(card)
    draw.text((50, 190), "Drone flight\ncontroller", fill=PAPER, font=font(56), spacing=14)
    draw.text((52, 356), "STM32H743, two motion sensors,\nfor ArduPilot firmware.\n"
              "4-layer board designed in KiCad.", fill=(178, 190, 202), font=font(22), spacing=10)
    card.save(ASSETS / "social-preview.png", optimize=True)
    pinout()


if __name__ == "__main__":
    main()
