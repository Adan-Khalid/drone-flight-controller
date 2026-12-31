# First power-up checklist

What to do with the first assembled board, in this order. No board has been built yet, so this is a plan and none of the boxes has a result.

**You need:** a bench supply with a current limit, a multimeter, an oscilloscope, load resistors or an electronic load, an ST-LINK or another SWD probe, a microSD card. Keep propellers off for everything on this page.

## 1. Without power

- [ ] Look at every part under a magnifier: right angle, no solder bridges, the USB-C and ESC connector pins especially.
- [ ] Measure the resistance to GND at `B+`, `5V` and `3V3`. None may be a short circuit.

## 2. First power

- [ ] Set the bench supply to 12 V with a 100 mA limit and connect it to the `B+` and `GND` battery pads. Stop if the supply goes into its limit.
- [ ] Measure 5 V on the `5V` pad and 3.3 V on the `3V3` pad.
- [ ] Swap the two wires at the same current limit: nothing may happen, because the reverse-battery circuit blocks. Swap them back.
- [ ] Raise the limit and note the idle current at 7.4 V and at 25.2 V.

## 3. Processor and firmware

- [ ] Tie `BOOT0` to `3V3`, connect USB and check that the computer finds ST's bootloader (DFU).
- [ ] Load the ArduPilot bootloader and Copter ([firmware/hwdef/README.md](../firmware/hwdef/README.md)).
- [ ] Connect Mission Planner. Both motion sensors and the barometer must show up.
- [ ] Record 60 seconds at rest. Compare the gyro noise with the datasheets: 3.8 mdps/√Hz for the ICM-45686 and 14 mdps/√Hz for the BMI088.

## 4. Power supply under load

- [ ] Load the 5 V pads with 2 A. Measure the ripple (target: below 50 mV peak to peak) and the step from 0.2 to 2 A.
- [ ] After 10 minutes at 2 A, measure the temperature of the 5 V regulator.
- [ ] Compare the battery voltage in ArduPilot with a multimeter at five voltages from 6 to 25 V (target: within 2 %).

## 5. Motors and logging

- [ ] Check a DShot600 signal on the oscilloscope at each motor output.
- [ ] Spin the motors without propellers and read their speed in Mission Planner.
- [ ] Log for 10 minutes to the microSD card and check that the log has no gaps.

Flying comes after all of this, only with a registered drone and only where the rules allow it ([docs/RESEARCH_LOG.md](RESEARCH_LOG.md), section 8).
