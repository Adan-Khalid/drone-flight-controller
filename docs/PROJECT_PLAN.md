# Project plan

Status, 31 Dec 2026: the design is finished (schematic, layout, simulations, fabrication files). The board has not been ordered or built, so sections 5 and 6 list bench and flight tests that are still open. Nothing here is a measurement on hardware. Sources for every fact below are in `RESEARCH_LOG.md` and `PARTS_SHORTLIST.md`.

## 1. Problem and users

A flight controller is the computer at the centre of a drone. It reads motion sensors (gyroscope and accelerometer) at kilohertz rates, estimates the drone's attitude and position, and sets each motor's speed so the drone stays where the pilot or the mission wants it. Getting this right on a circuit board is a real electronics problem:

- The motion sensors must measure tiny rotations while four motors a few centimetres away shake the frame and draw tens of amps from the same battery.
- The board runs from a flight battery that can sit anywhere between a nearly flat 2-cell and a fully charged 6-cell pack, with voltage spikes when motors brake.
- Motor commands (DShot) need hardware timers with DMA, so pin choices on the processor decide what the board can do.
- The firmware (ArduPilot) must be told exactly how the board is wired before it will run.

**Users of the result:** engineers who want an open flight controller design they can check line by line.

**What is new here:** not the idea of a flight controller (many exist). What this repo adds is the full engineering record that most hobby boards skip: written requirements, a pin plan checked against ArduPilot's timer and DMA rules, datasheet calculations compared with simulations, ERC and DRC on every change, a written layout review, and an ArduPilot board definition that is checked with ArduPilot's own tools.

## 2. Limits (stated in the README)

- A design for learning and research. Not certified, not for carrying people, not for flying over people or for any safety-critical use.
- Flight tests only where Pakistani law allows and with the permissions it requires (see `RESEARCH_LOG.md`, section on rules). Props off for all bench tests.
- LiPo batteries are charged on a proper balance charger, never left unattended, and never connected to the board on the bench without a current limit or a fuse.

## 3. Non-goals

- No custom flight-control software: the board runs ArduPilot unchanged except for the board definition.
- No on-board video, OSD or radio link: those connect as external modules.
- No ESC (motor driver) on this board: motors are driven by an external 4-in-1 ESC.
- No novelty claim.

## 4. Architecture

```mermaid
flowchart LR
    BAT[LiPo 2S to 6S<br/>6.0 to 25.2 V] --> PROT[Reverse-battery MOSFET<br/>LM74700-Q1<br/>surge clamp SMBJ30A]
    PROT --> BUCK[5 V buck regulator<br/>LT8641, up to 3.5 A]
    USB[USB-C 5 V<br/>ESD: USBLC6] --> MUX[Power path<br/>TPS2116]
    BUCK --> MUX
    MUX --> P5[5 V out to GPS, telemetry,<br/>receiver]
    MUX --> LDOA[3.3 V buck TLV62569<br/>processor, SD card]
    MUX --> LDOB[3.3 V low-noise TPS7A2033<br/>sensors only]
    LDOA --> MCU[STM32H743VIT6<br/>8 MHz crystal]
    LDOB --> IMU1[ICM-45686<br/>own SPI bus]
    LDOB --> IMU2[BMI088<br/>own SPI bus]
    LDOB --> BARO[DPS368 barometer]
    IMU1 --> MCU
    IMU2 --> MCU
    BARO --> MCU
    MCU --> SD[microSD<br/>4-bit SDMMC logs]
    MCU --> OUT[4 motor outputs<br/>DShot600, bidirectional]
    MCU --> SER[TELEM, GPS + I2C compass,<br/>RC input, spare UART]
    BAT -.-> SENSE[Battery voltage divider<br/>and ESC current input to ADC]
    SENSE --> MCU
```

| Block | Design decision | Why |
| --- | --- | --- |
| Input protection | Ideal-diode MOSFET for reverse battery, 30 V TVS for surges | A reversed plug or a motor-braking spike must not kill the board; a diode would waste power |
| 5 V regulator | LT8641 synchronous buck at 2 MHz, chosen over two cheaper TI parts for heat, size and current margin | Covers 6.0 to 26.7 V with margin (65 V rating) and powers every peripheral |
| Power path | TPS2116 priority switch between battery-fed 5 V and USB | Bench work on USB alone; no back-feeding into the computer when both are connected |
| Two 3.3 V rails | Small buck (TLV62569) for the processor and SD card; separate very low-noise LDO (TPS7A2033) behind a 10 Ω and 10 µF filter for the sensors | An LDO for the processor would overheat (0.6 W, 155 °C at 45 °C ambient; see `reports/design_calcs.md`); the sensors draw only 6.6 mA, so their LDO stays cool and keeps processor current steps and switching ripple out of the sensor supply |
| Processor | STM32H743VIT6 with 8 MHz crystal | Full ArduPilot feature set, existing reference pin maps, crystal frequency ArduPilot expects |
| Motion sensors | ICM-45686 and BMI088 on separate SPI buses, at the board centre, away from the regulator | Two independent EKF inputs from two makers; centre placement follows ArduPilot's mounting advice |
| Barometer | DPS368 on the sensor supply | In stock, ArduPilot driver, sealed package; placement and any cover follow ArduPilot's mounting guidance, read before layout |
| Logging | microSD on 4-bit SDMMC | Unlimited logs for the noise and vibration analysis |
| Outputs | 4 outputs on timers with DMA, all to the ESC connector; outputs 1 to 4 bidirectional DShot for RPM-based notch filtering (outputs 5 to 8 removed, DECISIONS D31) | ArduPilot's DMA rules decide which pins can do this; checked with ArduPilot's own processor |
| Connectors | JST GH with Pixhawk DS-009 pinouts for TELEM1 and GPS (with I2C); JST SH 8-pin for a 4-in-1 ESC; solder pads for the receiver, TELEM2, GPS2 and the serial LED; SWD pads | Standard cables fit; one-cable ESC connection |
| Board | 4 layers (signal, ground, power, signal), 36 x 36 mm, 30.5 mm M3 mounting, 1.6 mm, ENIG finish | Solid ground under the sensors; standard hobby frame mounting; flat pads for the LGA sensors |

## 5. Requirements

Each requirement has a target and the test that proves it. "Design target" means my own engineering choice, not a figure from a standard.

| ID | Requirement | Target | How it is verified |
| --- | --- | --- | --- |
| R1 | Battery input | Works from 6.0 to 25.2 V (2S empty to 6S full, computed from 3.0 and 4.2 V per cell); survives 26.7 V (6S high-voltage) and a reversed battery | Datasheet calculations at 6.0, 25.2 and 26.7 V (`reports/design_calcs.md`); bench supply sweep with current limit; reverse-polarity test at low current limit |
| R2 | 5 V supply | 2 A continuous to peripherals; ripple below 50 mV peak-to-peak at 2 A (design target); recovers from a 0.2 to 2 A step | Calculated ripple and soft-start time; scope measurement of ripple and a load step; compared in one figure |
| R3 | Sensor supply | 3.3 V from a separate LDO with at least 90 dB rejection at 1 kHz (datasheet: 95 dB) | KiCad simulation of the filter network plus datasheet PSRR; scope on the rail in a motor test |
| R4 | USB operation | Board runs and flashes from USB-C alone; switches to battery without resetting | Bench: plug and unplug with battery connected, check for resets in the ArduPilot log |
| R5 | Firmware | ArduPilot Copter builds for this board with scripting and FFT notch present; bootloader flashes over USB DFU | Firmware workflow in GitHub Actions; first flash on the bench |
| R6 | Motion sensors | Both detected; gyro noise density at rest within 2x of the datasheet value (design target): ICM-45686 3.8 mdps/√Hz, BMI088 0.014 °/s/√Hz | 60 s log at rest, raw IMU logging, Welch spectrum, compared with the datasheet line |
| R7 | Barometer | Detected; height noise at rest reported in cm | 60 s log at rest |
| R8 | Motor outputs | 4 outputs (5 to 8 removed, D31); DShot600 frames with correct bit timing (600 kbit/s gives a 1.67 µs bit, computed); RPM telemetry from a bidirectional DShot ESC on outputs 1 to 4 | Scope capture; props-off motor test with ESC RPM shown in Mission Planner |
| R9 | Ports | TELEM1 with flow control, GPS with I2C, RC input (CRSF or SBUS), TELEM2, spare UART, USB, SWD (CAN removed, D31) | Loop-back or device test on each port |
| R10 | Battery monitoring | Battery voltage error within 2 % from 6 to 25 V (design target); ESC current input read | Compare ArduPilot reading with a multimeter at 5 voltages |
| R11 | Logging | microSD logs at Copter's 400 Hz loop with no gaps over a 10-minute test | Log analysis script |
| R12 | Size and assembly | 36 x 36 mm, 30.5 mm mounting, under 10 g (design target); every part in stock at JLCPCB | KiCad board outline; scale; JLCPCB BOM check |
| R13 | Design checks | ERC and DRC clean with JLCPCB's limits (0.09 mm trace and space on 4 layers, 0.05 mm copper ring around a via, from its smallest 0.25 mm via with a 0.15 mm hole; 0.15 mm around part holes) | `kicad-cli` in CI on every push |
| R14 | Flight | Steady 2-minute hover; vibration (VIBE) below 30 m/s² and no accelerometer clipping, ArduPilot's guidance; EKF cores agree within a few degrees | Flight log analysis; only after registration and in legal airspace |

## 6. Verification plan

### Before ordering (proves the design on paper)

| Check | Tool | Pass condition |
| --- | --- | --- |
| Every pin has the function the plan gives it | netlist check, pin by pin, and ArduPilot's board-file processor | done: 0 mismatches, pass |
| DMA allocation for the board file | ArduPilot's `chibios_hwdef.py` at a pinned commit (`scripts/check_hwdef.py`, also in CI) | no unresolved DMA; IMU buses and motor timers on their own streams (done: pass) |
| Board file compiles | Firmware workflow in GitHub Actions (`.github/workflows/firmware.yml`) | done: bootloader and Copter build; scripting, FFT and ESC telemetry are in (`reports/firmware/firmware_build.md`) |
| Regulator: frequency limits, ripple, current limit, inductor, soft-start, conduction loss from 6.0 to 26.7 V | `scripts/design_calcs.py` with the LT8641 datasheet equations | R1 and R2 targets met with margin (done: `reports/design_calcs.md`) |
| Sensor supply filter (10 Ω and 10 µF before the LDO) | KiCad's simulator, AC analysis (`docs/SIMULATION_GUIDE.md`) | done: attenuation at both regulator frequencies matches the calculation |
| Battery divider and filter feeding the ADC | Python calculation and KiCad's simulator, step and AC analysis | done: settling and corner frequency match the calculation; full scale covers 26.7 V |
| DShot600 edge through the output resistor into the cable and ESC | KiCad's simulator, transient | done: 48 ns into 100 pF, well below the 1.67 µs bit |
| Trace widths for the supply currents | IPC-2221 formula in `scripts/design_calcs.py`; `hardware/gen/check_layout.py` measures the finished board | done: every power path is wide enough (`reports/hardware/layout_check.md`) |
| Electrical and layout rules | `kicad-cli sch erc`, `pcb drc` in CI | done: zero errors and zero warnings |
| Design review | `docs/DESIGN_REVIEW.md` | done: every point marked; what is left before an order is listed at its end |

### After the boards arrive

The order of the bench tests is in [BRING_UP.md](BRING_UP.md): resistance checks, first power with a current limit, firmware, sensors, power supply under load, motors without propellers, logging. A flight comes last: hover, vibration, FFT with and without the harmonic notch, agreement between the two EKF cores.

## 7. Cost

The current estimate, from the real parts list and prices read at LCSC and JLCPCB, is in [reports/hardware/cost.md](../reports/hardware/cost.md), made by `scripts/bom_cost.py`. Assembly is the largest part of the price for a small number of boards. The real price is known only from JLCPCB's quote for the uploaded files. Customs duty and taxes in Pakistan are not included.

## 8. Risks

| Risk | Likelihood | Effect | What I do about it |
| --- | --- | --- | --- |
| Pakistani rules: importing a "part of an unmanned aircraft" needs a registered importer (rule 41); a design or manufacture "facility" needs a certificate (rule 33); every drone must be registered (rule 4) | unknown | order held at customs or not allowed; flight not legal | Ask PCAA or the NUST department before ordering; consider ordering through NUST; register the test drone before any outdoor flight; bench and indoor tests first |
| A part goes out of stock between design and order (ICM-42688-P and the H743 tray part already show 0) | medium | redesign or delay | Shortlist alternatives; check stock again on the day of ordering; footprints shared with alternatives where possible |
| Processor bring-up fails (power pins, VCAP capacitors, crystal, BOOT0) | medium | board does not start | Follow ST's datasheet and the Pixhawk 6C pin map; SWD pads and test points; design review item for every power pin |
| DShot or bidirectional DShot not possible on some outputs because of DMA limits | medium | fewer RPM-filtered motors | Checked with ArduPilot's board-file processor (pass) |
| SD card does not work (it failed on a 2026 student H743 board) | medium | no logs | Follow the reference SDMMC wiring; review item; W25N01GV kept as a fallback |
| Switching noise or vibration reaches the motion sensors | medium | noisy gyro, poor flight | Separate low-noise LDO; regulator far from the sensors; solid ground plane; soft-mount the board; measure and report honestly |
| Parts are needed on both sides of a 36 x 36 mm board | happened (D26) | higher assembly cost ($51.12 setup for double-sided) | Accepted: a larger board would no longer fit the standard mounting |
| Customs delay or extra charges | medium | waiting weeks | DHL is faster |
| Damage during first power or motor tests; LiPo fire | low to medium | lost board; injury | Current-limited supply, props off, a fuse or smoke stopper on the battery, LiPo charged on a balance charger in a safe bag |
| ArduPilot does not accept the board upstream (student projects are a listed rejection reason) | high | board stays in my fork | Expected; the board file lives in this repo and builds from a fork |
| The STM32H743 chips delivered are silicon revision Y, which ST rates to 400 MHz instead of 480 MHz (DS12110) | unknown | slightly lower processor speed | ArduPilot runs on both; read the revision at bring-up and record it |
| Regulators run hotter than calculated (the calculations count only switch conduction loss) | medium | thermal shutdown in hot weather | Ground pours and thermal vias under the LT8641; measure temperature at 2 A on the bench before flying in summer |

## 9. What is done by hand and what is scripted

The schematic, the board layout, the calculations and the checks are scripts in this repo, so every step can be repeated: part positions and the critical copper are coordinates chosen by the layout rules, and a small router joins the rest. Bench and flight work would be done by hand.
