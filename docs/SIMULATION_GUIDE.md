# Circuit simulations

Three small circuits from the board, simulated with the ngspice library that KiCad 10 ships. Each run checks a hand calculation in [design_calcs.md](../reports/design_calcs.md) (section 7) with an independent tool. All ten checks agree; the numbers are in [comparison.md](../reports/sim/comparison.md).

| Circuit | Question | Answer | File |
| --- | --- | --- | --- |
| Battery voltage divider | Does the processor pin settle to the right voltage, and how fast? | yes, 1.669 V for a 26.7 V battery, within 1 % after 4.3 ms | `sim/battery_divider.cir` |
| Sensor supply filter | How much of the regulators' 1.5 and 2 MHz ripple gets through? | about one thousandth: -59.5 dB and -61.9 dB | `sim/sensor_filter.cir` |
| Motor output edge | Is a DShot600 edge still sharp behind the 220 Ω resistor? | yes, 48 ns into 100 pF, 2.9 % of a bit | `sim/motor_edge.cir` |

![Three simulation plots: the battery pin voltage settling to 1.669 V, the sensor filter falling to about -60 dB at the regulator frequencies, and a DShot600 pulse for five cable loads](../reports/figures/simulations.png)

*Left: battery voltage at the processor pin after a step. Middle: gain of the sensor supply filter. Right: one short DShot600 pulse at the ESC for five loads.*

## Run them

```bash
uv run python scripts/run_simulations.py
```

The script loads KiCad's ngspice library, runs the three files in `sim/`, writes the curves to `reports/sim/*.csv`, the comparison to `reports/sim/comparison.md` and the figure to `reports/figures/simulations.png`. It stops with an error when a result is more than 2 % from the calculation (0.2 dB for gains). `tests/test_simulations.py` checks that the part values in `sim/` are the ones on the board.

## A. Battery voltage divider

```
VBAT -- R9 150k --+-- VBAT_SENSE (processor pin)
                  |
          R10 10k + C19 100n
                  |
                 GND
```

The divider scales 26.7 V down to 1.669 V. The capacitor filters noise and feeds the converter's own sample capacitor. A step on the battery takes 4.3 ms to settle: that is fine for a voltage read a few times a second, and a motor-current spike of a few microseconds hardly moves the reading. Noise above 170 Hz is filtered.

## B. Sensor supply filter

```
5V -- R8 10 --+-- LDO input
              |
           C16 10u
              |
             GND
```

The two switching regulators run at 1.987 MHz and 1.5 MHz. A linear regulator rejects slow noise well but gets worse at high frequency, so this filter takes the MHz ripple out before it.

A real capacitor also has a small inductance. With an assumed 1 nH and 5 mΩ the filter is slightly better than ideal at both frequencies, because the capacitor resonates near 1.6 MHz, and gets worse above that (the dashed line). The inductance of the via and trace adds to it, so the capacitor sits right at the regulator.

## C. Motor output edge

```
processor pin -- R27 220 --+-- ESC input
                           |
                      CLOAD 100p (assumed)
                           |
                          GND
```

The 220 Ω resistor keeps a shorted ESC wire from pulling more than 15 mA out of the processor pin (its limit is 20 mA). With the capacitance of cable and ESC it also slows the edges. A DShot600 bit lasts 1.667 µs and its shortest pulse, a 0, is high for 0.625 µs. At 100 pF the edge takes 48 ns. Even at 500 pF, five times my assumption, the pulse still reaches 99.7 % of its height.

## Do one by hand in KiCad

To see a simulation inside KiCad's own window:

1. New project, open the schematic, press `A` and place `R` and `C` from the `Device` library, a `VPULSE` source and ground `0` from `Simulation_SPICE`.
2. Copy the values from the `.cir` file. For the frequency sweeps set the source's `ac` value to 1.
3. Name the wires with labels, so the simulator lists `V(ADC)` and not a number.
4. Inspect, Simulator, New Analysis Tab: `TRAN` or `AC` with the settings of the `.tran` or `.ac` line in the file. Run.
5. Tick a signal to plot it and use the two cursors to read values. Simulation, Add Tuned Value gives a slider for a part: try it on the motor output's capacitor.

## What this does not cover

- The 5 V and 3.3 V regulators: they are checked by datasheet calculations only.
- The finished board: trace inductance and the real cable and ESC input are not in these circuits. That needs an oscilloscope on a built board.
