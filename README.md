# Drone flight controller

**The design of an ArduPilot flight controller for a quadcopter: STM32H743 processor, two motion sensors from two makers, a barometer and microSD logging, drawn in KiCad 10 and checked by KiCad and by ArduPilot's own tools. Schematic and 4-layer board layout finished; designed, not built.**

![KiCad 10](https://img.shields.io/badge/KiCad-10.0.8-314cb0)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Hardware licence](https://img.shields.io/badge/hardware-CERN--OHL--P--2.0-green)
![CI](https://github.com/Adan-Khalid/drone-flight-controller/actions/workflows/ci.yml/badge.svg)

<p align="center">
  <img src="assets/board_angled.png" alt="3D render of the finished 36 by 36 mm flight controller board seen from above at an angle: processor in the middle, USB-C and GPS connectors on the far edge, ESC connector on the near edge" width="640">
</p>
<p align="center"><em>The finished layout, 36 x 36 mm on 4 layers (KiCad render, not a photo).</em></p>

## In plain words

A flight controller is the small computer at the centre of a drone. Many times a second it reads motion sensors, works out how the drone is tilted and moving, and sets each motor's speed to keep it steady. I designed the circuit of one from a blank page: chose every part, worked out the power supply from the datasheets, planned every processor pin so ArduPilot can use it, drew the schematic and laid out the board. Each step has a check that a reader can run.

## Results at a glance

| Check | Result | Source |
| --- | --- | --- |
| KiCad electrical rules check (ERC) | **0 violations** | `reports/kicad/erc.json` |
| KiCad design rules check (DRC) of the board | **0 violations, 0 unconnected items, 0 differences from the schematic** | `reports/kicad/drc.json` |
| Schematic compared pin by pin with the circuit description | **0 mismatches** over 113 parts and 81 nets | `reports/hardware/netlist_check.md` |
| ArduPilot's board-file processor: every peripheral that asks for DMA gets it, sensors and motors on their own streams | **pass** | `reports/firmware/hwdef_check.md` |
| ArduPilot Copter and its bootloader compiled for this board | **builds**, 1426 KB, 86 % of the space for it | `reports/firmware/firmware_build.md` |
| Three circuits simulated in KiCad's simulator against the hand calculations | **10 of 10 checks agree** | `reports/sim/comparison.md` |
| Parts cost per board (LCSC single-unit prices) | **$51.78**, 94 parts of 45 types | `reports/hardware/cost.md` |

## What is on the board

| | |
| --- | --- |
| Processor | STM32H743VIT6, rated up to 480 MHz (ArduPilot runs it at 400 MHz by default), 2 MB flash |
| Motion sensors | ICM-45686 and BMI088, each on its own SPI bus |
| Barometer | DPS368 |
| Logging | microSD, 4-bit |
| Battery | 2S to 6S (6.0 to 25.2 V), protected against reversed wires and surges |
| Motor outputs | 4, bidirectional DShot, through one 8-pin ESC connector |
| Ports | USB-C, TELEM1, GPS with I2C; solder pads for receiver, second telemetry, second GPS and LED strip |
| Board | 36 x 36 mm, 4 layers, 30.5 mm M3 mounting holes |
| Firmware | ArduPilot, with the board definition in `firmware/hwdef/` |

<p align="center">
  <img src="assets/pinout.png" alt="Pinout of the board: names of all pins of the GPS, telemetry and ESC connectors on the top side, and of the row of wire pads on the bottom side" width="820">
</p>
<p align="center"><em>What connects where. The same as a table, with the processor pins: <a href="docs/PIN_PLAN.md#connectors-and-pads">docs/PIN_PLAN.md</a>.</em></p>

## The problem

A flight controller has to measure tiny rotations while motors a few centimetres away shake the frame and draw tens of amps from the same battery, run from anything between a nearly flat 2-cell and a full 6-cell pack, and drive the motors with precise digital timing. The processor's pin choices decide what the firmware can do. Many open boards publish mainly the files; this repo also keeps the reasoning and the checks.

## Approach

```mermaid
flowchart LR
    BAT[LiPo 2S to 6S] --> PROT[Reverse-battery MOSFET<br/>and surge clamp]
    PROT --> BUCK[5 V buck regulator<br/>LT8641]
    USB[USB-C] --> MUX[5 V source select<br/>TPS2116]
    BUCK --> MUX
    MUX --> P5[5 V to GPS,<br/>telemetry, receiver]
    MUX --> B33[3.3 V buck TLV62569<br/>processor, microSD]
    MUX --> L33[Quiet 3.3 V TPS7A2033<br/>sensors only]
    B33 --> MCU[STM32H743<br/>processor]
    L33 --> IMU1[ICM-45686 IMU<br/>own SPI bus]
    L33 --> IMU2[BMI088 IMU<br/>own SPI bus]
    L33 --> BARO[DPS368 barometer]
    IMU1 --> MCU
    IMU2 --> MCU
    BARO --> MCU
    MCU --> SD[microSD logs]
    MCU --> OUT[4 motor outputs<br/>bidirectional DShot]
    MCU --> SER[TELEM1, GPS, receiver,<br/>TELEM2, second GPS]
```

The main choices, each in one line (details and alternatives in [docs/DECISIONS.md](docs/DECISIONS.md)):

- **Two motion sensors from two makers on separate SPI buses**, so a fault on one bus cannot stall the other and ArduPilot can compare them.
- **A buck regulator for the processor's 3.3 V.** The calculation showed a small linear regulator would reach 155 °C at typical load, above its 150 °C limit.
- **A separate quiet 3.3 V supply for the sensors**, behind an RC filter, so switching noise stays out of the measurements.
- **Battery sense divider of 150 kΩ / 10 kΩ**, so the processor's analog pin stays in range even at the surge clamp voltage (full scale 52.8 V).
- **The pin map starts from a flying ArduPilot board** (Matek H743) and is changed only where this board differs. ArduPilot's own tool checks it, and a test compares every pin in the firmware files with the schematic.

<p align="center">
  <img src="assets/schematic_power.png" alt="Power sheet of the schematic: battery input and protection, 5 V regulator, USB source select, 3.3 V regulator, quiet sensor supply and battery sensing, each in a titled box" width="820">
</p>
<p align="center"><em>The power sheet of the schematic. Every block has a title saying what it does. All four sheets: <a href="docs/schematic.pdf">docs/schematic.pdf</a>.</em></p>

The schematic is generated from one Python file, `hardware/gen/circuit.py`, which lists every part, value, footprint, LCSC number and pin net. That keeps every connection reviewable as text: change a line, regenerate, and the checks run again. How each piece works is explained, with questions and short answers, in [docs/LEARNING.md](docs/LEARNING.md).

## Simulations

<p align="center">
  <img src="reports/figures/simulations.png" alt="Three plots: battery voltage at the processor pin settling to 1.669 V, the sensor supply filter falling to about -60 dB at the regulator frequencies, and a DShot600 pulse for five cable loads" width="820">
</p>
<p align="center"><em>Left: the battery reading settles where the calculation says. Middle: the sensor filter cuts the regulators' ripple about 1000 times (ideal parts). Right: the motor signal stays sharp for realistic cable loads.</em></p>

One command runs them with the simulator that ships with KiCad and compares each result with the hand calculation. What each circuit does and why: [docs/SIMULATION_GUIDE.md](docs/SIMULATION_GUIDE.md).

## What a board would cost

| Way to get one | Cost per board | Source |
| --- | --- | --- |
| Build it at JLCPCB: 2 assembled (plus 3 bare), E-POST shipping | $155.50 | `reports/hardware/cost.md` |
| Build it at JLCPCB: 5 assembled, E-POST shipping | $98.58 | `reports/hardware/cost.md` |
| Buy a Holybro Kakute H7 V2 (same processor, one IMU) | $52.00 | `reports/hardware/cost.md` |

Most of the difference is JLCPCB's fixed assembly fees ($152.81, the same for 2 boards or 20, `reports/hardware/cost.md`), which a factory spreads over thousands of boards. So this board is not about price: it shows the design work. For flying, a ready-made board is the cheaper choice.

## The board layout

<p align="center">
  <img src="assets/board_top.png" alt="3D render of the top side of the 36 by 36 mm board: processor in the middle, 5 V regulator on the left, connectors on three edges" width="400">
  <img src="assets/board_bottom.png" alt="3D render of the bottom side: microSD socket, two motion sensors, barometer, and a row of labelled wire pads" width="400">
</p>
<p align="center"><em>Top and bottom (KiCad render, not a photo). 30.5 mm mounting holes.</em></p>

The rules came first: current widths, short switching loops, a ground layer without traces, the crystal beside its pins, sensors far from heat. They are written down in [docs/LAYOUT_PLAN.md](docs/LAYOUT_PLAN.md).

- **Placement by hand.** An earlier automatic placement put the crystal 9 mm from its pins, and an autorouter then left 15 to 21 connections open. So I placed every part by the rules and started the routing again.
- **Critical copper by hand:** battery path, both regulators, crystal, USB.
- **The rest by a small router in this repo** (`hardware/gen/router.cpp`), which uses the same clearances as KiCad's rules.
- **Measured afterwards.** A script measures the narrowest copper on every power path, the USB and crystal lengths and the sensor distances ([report](reports/hardware/layout_check.md)). It found one 5 V path too narrow, and I widened it.
- **Reviewed against a published checklist**, with the open points listed: [docs/DESIGN_REVIEW.md](docs/DESIGN_REVIEW.md).

The files a board house needs are in `hardware/fab/`.

<p align="center">
  <img src="assets/copper_layers.png" alt="The four copper layers: top signals, solid ground, power plane, bottom signals" width="820">
</p>
<p align="center"><em>The four copper layers, all seen from the top side. The ground layer has no traces at all.</em></p>

## Quickstart

```bash
git clone https://github.com/Adan-Khalid/drone-flight-controller.git
cd drone-flight-controller
uv sync --group dev
uv run pytest                               # calculations and circuit tests
uv run python scripts/design_calcs.py       # power supply and signal calculations
uv run python scripts/run_simulations.py    # circuit simulations (needs KiCad 10 or ngspice)
uv run python scripts/check_hwdef.py        # ArduPilot pin and DMA check
uv run python scripts/bom_cost.py           # parts list and cost, with today's LCSC prices
bash scripts/kicad_checks.sh                # ERC and DRC (needs KiCad 10)
bash hardware/gen/make_board.sh             # place, route and check the board again (KiCad 10, g++)
```

Open the project in KiCad 10: `hardware/kicad/dronefc.kicad_pro`.

## Data

No dataset. Facts come from part datasheets, JLCPCB's and LCSC's pages and ArduPilot's source; each one is listed with its link in [docs/RESEARCH_LOG.md](docs/RESEARCH_LOG.md).

## Limitations and next steps

- Not built and not tested. Every number above is a calculation or a check, not a measurement.
- The firmware compiles for this board, but it has never run on one.
- A clean rule check proves clearances and connections, not that the circuit works. That needs a built board on the bench, and none has been ordered.
- Connect 2S and 3S packs to the battery solder pads. One pin of the ESC connector is rated 1 A, which is enough only from 4S up ([report](reports/hardware/layout_check.md)).
- The points still open before an order are listed at the end of [docs/DESIGN_REVIEW.md](docs/DESIGN_REVIEW.md).
- The simulations cover three small circuits. The two switching regulators are checked by datasheet calculations only.
- To keep a 4-layer board possible, the CAN port, motor outputs 5 to 8 and the buzzer were dropped (decision D31): this is a quadcopter controller.
- A design for learning and research. It is not certified and must not be used where people could be hurt.

## Tools used

| Tool | Where it shows |
| --- | --- |
| KiCad 10 (schematic, 4-layer layout, ERC, DRC, Gerbers, 3D render) | `hardware/kicad/`, `reports/kicad/`, `hardware/fab/`, `assets/` |
| Python with KiCad's `pcbnew` library | `hardware/gen/build_board.py`, `hardware/gen/finish_board.py`, `hardware/gen/check_layout.py` |
| C++ grid router | `hardware/gen/router.cpp` |
| ArduPilot board definition, its DMA tool and a firmware build | `firmware/hwdef/DroneFC-H743/`, `scripts/check_hwdef.py`, `tests/test_hwdef.py`, `.github/workflows/firmware.yml` |
| KiCad's simulator (ngspice) from Python | `sim/`, `scripts/run_simulations.py`, `reports/sim/` |
| Datasheet calculations in Python | `src/fcboard/`, `scripts/design_calcs.py`, `tests/test_calcs.py` |
| BOM and cost from LCSC data | `scripts/bom_cost.py`, `reports/hardware/cost.md` |
| pytest, ruff and GitHub Actions | `tests/`, `.github/workflows/ci.yml` |

## What is in this repository

| Folder | Contents |
| --- | --- |
| `hardware/kicad/` | KiCad 10 project: schematic, board, rules, part library |
| `hardware/fab/` | Gerbers, drill files, parts list and part positions for the board house |
| `hardware/gen/` | scripts that draw, route, check and export the board |
| `firmware/hwdef/` | ArduPilot board definition |
| `sim/`, `scripts/`, `src/`, `tests/` | circuit simulations, calculations and their tests |
| `docs/` | decisions, layout rules, design review, pin plan, explanations, [first power-up checklist](docs/BRING_UP.md), [schematic PDF](docs/schematic.pdf) |
| `reports/` | every generated result quoted on this page |

## Licence and citation

Hardware: CERN-OHL-P-2.0. ArduPilot board files: GPL-3.0-or-later. Scripts: MIT. Documentation and figures: CC BY 4.0. Details in [LICENSE.md](LICENSE.md); to cite, see [CITATION.cff](CITATION.cff).
