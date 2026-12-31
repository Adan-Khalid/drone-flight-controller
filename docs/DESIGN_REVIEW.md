# Layout self-review

The layout checked against a published checklist: Andrew Zonenberg's [pcb-checklist](https://github.com/azonenberg/pcb-checklist), layout section (read 2026-12-29). Points that do not apply to this board (flex, edge-launch and FPC connectors, card guides, panel cuts) are left out.

This is my own review of a design. The board has not been built, so nothing here is a measurement on hardware. Numbers come from [layout_check.md](../reports/hardware/layout_check.md), [placement.md](../reports/hardware/placement.md) and `reports/kicad/drc.json`.

**Marks:** OK means checked and fine. NOTE means acceptable, with a reason. OPEN means it must be done before ordering.

## General

| Point | Mark | Finding |
| --- | --- | --- |
| Rule check clean | OK | KiCad 10.0.8: 0 violations, 0 unconnected items, 0 differences from the schematic, all severities at KiCad's defaults |
| Schematic matches | OK | pin-by-pin comparison with the circuit description: 0 mismatches |
| Values the datasheets ask for | OK | checked again at the end. The reverse-battery controller had no input capacitor and a charge pump capacitor at the exact minimum; both are fixed (decision D40) |

## Decoupling

| Point | Mark | Finding |
| --- | --- | --- |
| Capacitors close to their pins | OK | every processor supply capacitor is within 2 mm of its pin, pad centre to pad centre; both regulator input capacitors within 1.8 mm |
| Low-inductance mounting | NOTE | no vias in pads, because filled vias cost extra. The nearest ground via is 1.0 mm from a ground pad in the median and 3.0 mm at most; the ground pours on both sides join the pads to it. Three processor capacitors sit on the bottom under their pins and connect through vias |

## Manufacture

| Point | Mark | Finding |
| --- | --- | --- |
| Rules inside the board house's limits | OK | 0.10 mm trace and space (limit 0.09), via hole 0.2 mm; see [LAYOUT_PLAN.md](LAYOUT_PLAN.md) section 2 |
| Few features at the limit | NOTE | signals are 0.15 mm wide; less than 1 mm of trace in total is 0.10 mm |
| Stack-up and finish named | OK | JLC04161H-7628 and ENIG, in the KiCad board setup |
| Fiducials | OK | three on each side, 1 mm copper in a 2 mm mask opening, not symmetric, so the machine can tell the board's direction |
| Layer number markers | NOTE | none; the Gerber file names carry the layer order |
| Part angles for assembly | OPEN | worked out by laying JLCPCB's drawing of each part over KiCad's. Not confirmed until the order preview shows every part the right way round |

## USB pair and fast signals

| Point | Mark | Finding |
| --- | --- | --- |
| Routed together, matched | NOTE | 18.1 mm and 21.9 mm, no vias. The difference is about 23 ps, against 83 ns for one bit at full speed (12 Mbit/s), the only USB speed used here |
| Clear of noise sources | OK | the pair stays over 9 mm from the 3.3 V inductor and over 20 mm from the 5 V one |
| Return path under fast signals | OK | the ground plane has no traces; sensor buses and microSD do not cross the gap in the power plane |
| Slow signals over the gap | NOTE | some do on the bottom layer (UARTs, LED data, battery sense, debug clock); listed in the measurement report |

## Power

| Point | Mark | Finding |
| --- | --- | --- |
| Connectors rated for the current | OK | one pin of the ESC connector is rated 1 A. At the worst-case 5 V load the board draws 0.83 A from an empty 4S pack, but 1.11 A from 3S and 1.67 A from 2S. My first layout had only that pin. Two solder pads now carry the battery for 2S and 3S (decision D38); the connector is fine from 4S up |
| Load budget | NOTE | it still counts 0.57 A for the dropped CAN port. I keep that as reserve for an LED strip on the 5 V pads (decision D37) |
| Width for the current | OK | every power path carries more than its worst-case load at a 10 °C rise; the tightest is the east input of the 5 V regulator, 1.9 A against 1.67 A |
| Planes not cut by vias | NOTE | 20 openings in the ground plane are shared by two or more vias; the longest is 2.0 mm. The first version had a 5.6 mm opening under the battery path, so I set the power vias at least 1 mm apart |
| Small switching loops | OK | each input capacitor sits beside its input pin on the same side; the switch node is one short area. Its bootstrap connection runs 4 mm on In2.Cu under the part |

## Sensors

| Point | Mark | Finding |
| --- | --- | --- |
| Away from noise and heat | OK | both motion sensors are over 11 mm from the 5 V regulator and its inductor, and over 14 mm from the 3.3 V ones |
| Processor heat | NOTE | the motion sensors sit 4.5 and 5.4 mm from the processor's centre, on the other side of the board. They will warm up with it; ArduPilot's temperature calibration covers steady drift |
| Direction | OK | rotations in `hwdef.dat` match the pad positions and the datasheet axes |
| Barometer | NOTE | it faces down; it needs open-cell foam over it in the drone to keep propeller wind off |

## Mechanics

| Point | Mark | Finding |
| --- | --- | --- |
| Parts not overlapping | OK | KiCad checks every part's keep-clear outline: no overlaps |
| Screw clearance | OK | no copper on the outer layers within 3.25 mm of a hole centre, no parts within 3.45 mm; room for an M3 screw head or a grommet up to 6.5 mm wide |
| Holes isolated | OK | not plated, not connected |
| Connectors reachable | OK | USB north, card east, cables south, north and east |
| 3D models against footprints | OK | looked at KiCad's 3D view of both sides, USB-C socket included: pins sit on their pads |
| Room for cables and card | NOTE | GPS and USB sit side by side on the north edge; try both plugs together on the 1:1 print |
| Printed 1:1 and checked with real parts | OPEN | do this before ordering |

## Heat and soldering

| Point | Mark | Finding |
| --- | --- | --- |
| Thermal gaps on ground pads | OK | yes by default. Solid on 19 pads of the power parts for heat, and on 5 pads (USB-C ground, one BMI088 pin) where the gaps do not fit |
| Even heating of small parts | NOTE | the capacitors with one solid ground pad heat unevenly in the oven; look at them first after assembly |
| Vias in pads | OK | none |
| Paste on test pads | OK | none |

## Printing

| Point | Mark | Finding |
| --- | --- | --- |
| Text size and position | NOTE | 0.8 mm high, never over a pad. Several names cross a 0.2 mm via, which can leave a small gap in a letter |
| Name, revision, year | OK | bottom side; no box for a serial number |
| Every wire pad named | OK | and an arrow for the front |

## Before ordering

1. Print the board 1:1 and lay the connectors on it.
2. Check the angle of every part in the order preview.
3. Read the parts list again for stock. On 31 December 2026 JLCPCB had only two of the microSD sockets ([cost report](../reports/hardware/cost.md)).
