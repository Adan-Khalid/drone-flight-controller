# Board layout plan

How the 36 x 36 mm board is laid out and why. The positions are in `hardware/gen/layout.py`, the hand-drawn copper in `hardware/gen/copper.py`, and the measured results in [reports/hardware/layout_check.md](../reports/hardware/layout_check.md) and [reports/hardware/placement.md](../reports/hardware/placement.md). The self-review is in [DESIGN_REVIEW.md](DESIGN_REVIEW.md).

The board is designed, not built. Nothing here has been measured on hardware.

## 1. Layers

JLCPCB's standard 4-layer build JLC04161H-7628, 1.6 mm thick.

| Layer | Use | Reason |
| --- | --- | --- |
| F.Cu (top) | parts, signals, ground pour | sits 0.21 mm above the ground plane |
| In1.Cu | ground plane, no traces at all | every top trace has its return current straight below it |
| In2.Cu | +5 V plane, with a +3.3 V area under the processor | supplies reach any part through one via; a few short traces also use it (total length in the report) |
| B.Cu (bottom) | sensors, microSD, wire pads, signals, ground pour | sits 0.21 mm below the power plane |

## 2. Rules

My rules, all inside what JLCPCB can make at no extra cost.

| Item | Rule here | JLCPCB limit |
| --- | --- | --- |
| Trace and space | 0.10 mm | 0.09 mm |
| Battery-side clearance | 0.127 mm | 0.09 mm |
| Via | 0.45 mm with a 0.2 mm hole; 0.6 / 0.3 mm on power | 0.25 mm with a 0.15 mm hole |
| Plated through-hole to trace | 0.28 mm | 0.28 mm |
| Surface pads on different nets | 0.15 mm | 0.15 mm |
| Inner planes to vias | 0.127 mm, power vias at least 1 mm apart so copper stays between them | 0.09 mm |
| Via hole to via hole | 0.20 mm | 0.20 mm |
| Copper to board edge | 0.25 mm | 0.20 mm |

## 3. Currents and copper

The loads come from [reports/design_calcs.md](../reports/design_calcs.md): the 5 V rail needs 1.68 A and the 3.3 V rail 0.56 A in the worst case. For a 10 °C rise an outer trace needs 0.30 mm for 1 A and 0.78 mm for 2 A. Thin inner copper needs about six times that, so high current on In2.Cu only runs in planes.

So the power path is drawn as copper areas, not traces, and changes layer through groups of vias.

## 4. Where things go

The battery enters at the south-west corner and runs up the west side in the order of the circuit, so its current never crosses the rest of the board:

battery pads and ESC connector J1, reverse-battery MOSFET Q1, surge clamp D1, 5 V regulator U2, inductor L1, output capacitor C9, power switch U3, then the 5 V plane.

| Group | Place | Reason |
| --- | --- | --- |
| Processor U7 | centre of the top side | shortest average distance to everything |
| 5 V regulator U2 | west edge | an input capacitor sits beside each of its two input pins, which keeps the fast current loops small; the switch node is one short copper area to the inductor |
| 3.3 V regulator U4 | bottom, north edge | next to the +3.3 V area it feeds, and far from the sensors |
| Crystal Y1 | beside pins 12 and 13 | no vias, no other trace between its pads, ground plane below |
| USB-C J3 | north edge | the pair runs over ground, through the protection part U6, to pins 70 and 71 without a via |
| Motion sensors U8, U9 | bottom, near the centre | far from regulators, inductors, screws and edges, so heat, magnetic noise and board bending reach them least; each has its own SPI bus |
| Barometer U10 | bottom, south | away from both regulators |
| microSD J2 | bottom, east edge | the card slides out at the side |
| Battery pads `B+` and `GND` | top, beside the ESC connector | bare copper for thicker wires: one connector pin is rated 1 A, too little for 2S and 3S packs |
| ESC, GPS, telemetry | south, north, east edges | cables leave without crossing the board |
| Receiver, second telemetry, LED and 5 V pads | one row on the south edge, underneath | easy to solder by hand, all in one place |

## 5. Order of routing

1. Drawn by hand, as coordinates in `copper.py`: battery path, both regulators, crystal, USB pair, processor supply pins to their capacitors.
2. Routed by script: sensor buses and microSD first, then all other signals. The router (`hardware/gen/router.cpp`) lets nets overlap at first and raises the price of shared spots every round until none is shared. It uses the same clearances as KiCad's rules.
3. Ground pours on both outer layers, tied to the ground plane by a regular grid of vias.
4. KiCad's design rule check decides. No rule was loosened to pass it.

An earlier attempt with Freerouting on an automatic placement left 15 to 21 connections open. That placement also broke my own rules: the crystal sat 9 mm from its pins and several pads were on the wrong side of the board. So both changed, first the placement, then the router.

## 6. Accepted compromises

- Some slow signals on the bottom cross the gap between the +5 V and +3.3 V copper. They are listed in the measurement report. The sensor buses and microSD stay over one area.
- The bootstrap connection of the 5 V regulator runs 4 mm on In2.Cu under the part, because the part sits between its two ends.
- There is no room for test points on every net. The debug pads cover SWD, reset, boot, 3.3 V and ground.

## Rebuild

```bash
bash hardware/gen/make_board.sh
```

This places, routes, finishes and checks the board. It needs KiCad 10 and a C++ compiler.
