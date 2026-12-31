"""Hand placement of every part, in board millimetres (origin at the board centre, y downwards).

Each entry is side (F top, B bottom), x, y, rotation in degrees. The reasons behind the groups are
in docs/LAYOUT_PLAN.md. hardware/gen/build_board.py checks overlaps, the board edge and
the mounting holes, then puts the parts on the board.
"""

from __future__ import annotations

HALF = 18.0              # 36 x 36 mm board
CORNER_R = 2.0
HOLE_XY = 15.25          # 30.5 mm mounting pattern
HOLE_KEEP = 3.45         # radius of the M3 hole footprint's own courtyard

UX, UY = -13.75, 6.85    # the 5 V regulator; its parts are placed relative to it
QX, QY = -9.2, 12.4      # reverse-battery MOSFET
U4X, U4Y = -5.6, -15.9   # the 3.3 V regulator

PLACE = {
    # processor and connectors
    "U7": ("F", 1.5, 0.5, 0),
    "J6": ("F", -5.75, -14.755, 180),
    "J3": ("F", 6.4, -14.305, 180),
    "J1": ("F", -3.7, 14.675, 0),
    "TP7": ("F", -10.7, 13.35, 0),     # battery wires: plus inside, ground at the edge
    "TP8": ("F", -10.7, 16.45, 0),
    "J5": ("F", 14.755, 2.0, 90),
    "J2": ("B", 9.275, -1.6, 270),
    # 5 V regulator: input capacitors on both input pin pairs, switch node to the north
    "U2": ("F", UX, UY, 180),
    "C3": ("F", UX - 3.2, UY - 0.9, 90),
    "C4": ("F", UX + 2.82, UY - 1.15, 90),
    "C2": ("F", -8.55, 7.05, 90),
    "C6": ("F", UX + 3.0, UY + 0.9, 0),
    "C7": ("F", UX + 3.0, UY + 2.0, 0),
    "R1": ("F", UX - 3.03, UY + 1.2, 180),
    "C5": ("F", UX - 3.03, UY + 2.3, 180),
    "R2": ("F", -12.5, 9.95, 180),
    "R3": ("F", -14.6, 9.95, 180),
    "C8": ("F", -12.53, 11.0, 180),
    "L1": ("F", UX, 1.65, 90),
    "C9": ("F", UX, -2.45, 180),
    # 5 V power path
    "U3": ("F", -12.3, -5.75, 0),
    "C11": ("F", -12.55, -8.2, 180),
    "C10": ("F", -10.15, -5.39, 270),
    "R4": ("F", -15.0, -4.7, 0),
    "R5": ("F", -15.0, -5.8, 180),
    # reverse-battery protection and surge clamp
    "Q1": ("B", QX, QY, 180),
    "U1": ("B", -4.4, 12.6, 180),
    "C1": ("B", -4.4, 10.25, 180),
    "C42": ("B", -6.2, 8.85, 90),
    "D1": ("B", -14.0, 8.15, 0),
    # crystal
    "Y1": ("F", -9.3, 0.3, 270),
    "C32": ("F", -9.67, -2.4, 0),
    "C33": ("F", -8.93, 3.0, 180),
    # processor supply
    "C21": ("B", -5.9, -0.75, 90),
    "C22": ("F", -4.35, 9.85, 180),
    "C23": ("F", 8.45, 9.85, 0),
    "C24": ("F", 11.26, -6.2, 0),
    "C25": ("F", -4.35, -8.85, 0),
    "C26": ("B", -6.4, -3.75, 180),
    "C27": ("B", -5.9, 4.3, 90),
    "C28": ("F", -8.35, 4.05, 180),
    "C29": ("F", 5.9, 10.15, 180),
    "C30": ("F", 11.9, -4.85, 0),
    # boot, reset, status LEDs
    "R12": ("F", -2.15, -8.85, 180),
    "C31": ("B", -5.9, 1.95, 270),
    "R13": ("F", -8.6, -5.15, 180),
    "R14": ("F", -8.6, -4.05, 180),
    "D2": ("F", -9.1, -7.14, 0),
    "D3": ("F", -9.1, -8.9, 0),
    # debug pads
    "TP2": ("F", 16.7, -10.75, 0),
    "TP1": ("F", 16.7, -8.05, 0),
    "TP6": ("F", 16.7, -5.35, 0),
    "TP5": ("B", -3.6, -8.4, 0),
    "TP4": ("B", -3.6, -6.2, 0),
    "TP3": ("B", -13.6, 1.0, 0),
    # sensors
    "U8": ("B", -2.7, -1.0, 0),
    "C34": ("B", -0.25, -1.15, 270),
    "C35": ("B", -2.9, -3.3, 0),
    "U9": ("B", -2.6, 4.0, 0),
    "C37": ("B", -2.0, 1.37, 0),
    "C36": ("B", -3.2, 6.45, 0),
    "U10": ("B", 4.0, 10.5, 0),
    "C38": ("B", 1.7, 10.0, 90),
    "C39": ("B", 6.2, 10.6, 90),
    "R15": ("B", 4.1, 8.2, 0),
    "R16": ("B", 6.4, 8.2, 0),
    # sensor supply
    "R8": ("B", -11.7, -7.9, 0),
    "C16": ("B", -12.0, -5.9, 0),
    "U5": ("B", -10.9, -2.9, 0),
    "C17": ("B", -14.05, -2.4, 180),
    "C18": ("B", -7.75, -1.95, 0),
    # battery voltage and current sense filters
    "C19": ("B", -7.9, 1.0, 180),
    "R10": ("B", -7.9, 2.1, 180),
    "R9": ("B", -10.1, 2.1, 0),
    "C20": ("B", -7.9, 3.2, 180),
    "R11": ("B", -10.1, 3.2, 0),
    # microSD
    "C41": ("B", -0.25, -3.15, 90),
    "C40": ("B", -0.8, -6.0, 90),
    "R17": ("B", 3.82, -10.15, 0),
    "R21": ("B", 6.0, -10.15, 0),
    "R20": ("B", 8.2, -10.15, 0),
    "R18": ("B", 9.4, 7.0, 180),
    "R19": ("B", 11.6, 7.0, 180),
    # 3.3 V regulator
    "U4": ("B", U4X, U4Y, 180),
    "C12": ("B", U4X, -12.95, 0),
    "L2": ("B", -2.2, -15.25, 0),
    "C14": ("B", 0.17, -15.95, 90),
    "C15": ("B", 0.17, -12.4, 270),
    "R7": ("B", -8.7, -17.0, 180),
    "R6": ("B", -8.7, -15.95, 0),
    "C13": ("B", -8.7, -14.9, 0),
    # USB
    "U6": ("F", 13.9, -8.82, 90),
    "R22": ("B", 7.9, -13.4, 0),
    "R23": ("B", 4.9, -13.4, 0),
    # GPS I2C pull-ups
    "R26": ("F", -7.6, -10.75, 0),
    "R25": ("F", -5.5, -10.75, 0),
    # motor outputs
    "R27": ("F", -2.7, 10.3, 270),
    "R28": ("F", -1.6, 10.3, 270),
    "R29": ("F", -0.5, 10.3, 270),
    "R30": ("F", 0.6, 10.3, 270),
    "R35": ("B", 7.9, 12.9, 0),
}

# wire pads: one row along the south edge, underneath, in the order the traces arrive
SOUTH_PADS = ["TP11", "TP12", "TP13", "TP14", "TP22", "TP23", "TP18", "TP19", "TP15", "TP20", "TP21"]
for _i, _ref in enumerate(SOUTH_PADS):
    PLACE[_ref] = ("B", round((_i - 5) * 2.1, 2), 16.4, 0)

# kept free of parts: the silkscreen names of the wire pads
LABEL_STRIPS = {"F": [], "B": [(-11.5, 14.4, 11.5, 15.3)]}
# silkscreen names: side, text, x, y, and an angle for names that stand upright
LABELS = [
    ("F", "CLK", 16.7, -12.05), ("F", "DIO", 16.7, -9.4), ("F", "GND", 16.7, -6.7),
    ("F", "GPS1", -2.7, -10.8), ("F", "USB", 0.6, -10.8), ("F", "ESC", -4.3, 11.2),
    ("F", "B+", -10.7, 11.75), ("F", "GND", -12.15, 16.45, 90),
    ("F", "TELEM1", 14.7, 8.3), ("F", "FRONT", 11.4, 14.6),
    ("B", "3V3", -5.6, -8.4), ("B", "BOOT0", -6.25, -5.75), ("B", "NRST", -13.6, -0.25),
    ("B", "SD", 14.5, 6.4), ("B", "DroneFC-H743", 13.2, -13.0), ("B", "REV A 2026", 14.5, -11.7),
]
ARROW = (11.4, 13.6, 10.2)          # points to the front of the drone: x, tail y, tip y
# camera marks for the assembly machine: side, x, y; no traces inside FIDUCIAL_KEEP
FIDUCIALS = [("F", -16.5, -10.5), ("F", 16.5, 10.5), ("F", 7.5, 15.5),
             ("B", -16.5, -10.5), ("B", 16.5, 10.5), ("B", 6.4, -16.2)]
FIDUCIAL_KEEP = 1.15
OVERHANG = {"J3": 0.5, "J2": 0.2}   # USB-C and microSD fronts stand slightly past the edge
ON_EDGE = {"J1", "J2", "J3", "J5", "J6"}
