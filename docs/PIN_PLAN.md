# Pin plan

Which processor pin does what, for the STM32H743VIT6 (LQFP100). This is the plan the schematic is drawn from and the source of the ArduPilot board file `firmware/hwdef/DroneFC-H743/hwdef.dat`.

## Where it comes from

Choosing pins on an STM32 for ArduPilot is constrained by three things at once: which pins can carry each peripheral (the chip's alternate functions), which timers can drive motors with DMA (needed for DShot), and how many DMA streams exist. Rather than solving this from scratch, the plan starts from ArduPilot's own board files for the **Matek H743** (`MatekH743` and its bidirectional-DShot variant `MatekH743-bdshot`). They use the same chip in the same 100-pin package (only ports A to E), and ArduPilot builds and flies them. I then changed it for this board:

| Changed | From the Matek board | On this board | Why |
| --- | --- | --- | --- |
| IMU 1 | ICM-42688-P on SPI1 | ICM-45686 on SPI1 (same pins) | ICM-42688-P out of stock; ArduPilot's Invensensev3 driver supports the ICM-45686 (ID 0xE9) |
| IMU 2 | ICM-42605 / ICM-20602 on SPI4 | BMI088 on SPI4, two chip selects (accelerometer PE11, gyroscope PC13) | Second maker for the second EKF core; the BMI088 has separate accelerometer and gyroscope chips inside |
| Barometer | DPS310 on I2C2 | DPS368 on I2C2 | DPS368 uses ArduPilot's DPS310 driver (as on the HGLRC H743 board file) |
| OSD | MAX7456 on SPI2 | removed | No analog video on this board |
| Battery divider | scale 11.0 | scale 16.0 | 150 k / 10 k divider keeps the ADC pin below 3.3 V at the 48.4 V surge clamp (D8) |
| Motor outputs | 12 outputs | 4 outputs, the bidirectional-DShot map (8 until D31) | A quadcopter needs 4; RPM telemetry for the harmonic notch |
| Extra analog inputs, PINIO, external SPI | used | left free | Fewer parts; the pins stay free for later |

## Pin table

| Pin | Function | Peripheral | Goes to | Note |
| --- | --- | --- | --- | --- |
| PH0, PH1 | HSE oscillator | RCC | 8 MHz crystal | ArduPilot expects 8 or 24 MHz |
| PA11, PA12 | USB D-, D+ | OTG_FS | USB-C | |
| PA13, PA14 | SWDIO, SWCLK | SWD | debug pads | first bring-up with a debug probe |
| BOOT0 | boot mode | | pull-down plus pad | high at power-up enters the ST DFU bootloader |
| PA5, PA6, PD7 | SCK, MISO, MOSI | SPI1 | ICM-45686 | own bus, DMA not shared |
| PC15 | IMU1_CS | GPIO | ICM-45686 CS | |
| PE12, PE13, PE14 | SCK, MISO, MOSI | SPI4 | BMI088 | own bus, DMA not shared |
| PE11 | BMI088_A_CS | GPIO | BMI088 accelerometer CS | |
| PC13 | BMI088_G_CS | GPIO | BMI088 gyroscope CS | |
| PB10, PB11 | SCL, SDA | I2C2 (bus 0) | DPS368 barometer | on board |
| PB6, PB7 | SCL, SDA | I2C1 (bus 1) | GPS1 connector | external compass |
| PC0 | battery voltage | ADC1 channel 10 | 150 k / 10 k divider with 100 nF | `HAL_BATT_VOLT_SCALE 16.0` |
| PC1 | battery current | ADC1 channel 11 | ESC current sensor | scale set per ESC |
| PE3, PE4 | LED0, LED1 | GPIO | status LEDs | |
| PE7, PE8, PE10, PE9 | RX, TX, CTS, RTS | UART7 = SERIAL1 | TELEM1 connector | flow control for telemetry radios |
| PA10, PA9 | RX, TX | USART1 = SERIAL2 | TELEM2 pads | |
| PD5, PD6 | TX, RX | USART2 = SERIAL3 | GPS1 connector | with I2C1 |
| PD9, PD8 | RX, TX | USART3 = SERIAL4 | GPS2 pads | |
| PE0, PE1 | RX, TX | UART8 = SERIAL5 | RX on the ESC connector (telemetry in); TX not wired | `SERIAL5_PROTOCOL 16` |
| PB8, PB9 | RX, TX | UART4 = SERIAL6 | not wired | kept in the board file |
| PC7, PC6 | RX, TX | USART6 = SERIAL7 | receiver pads | `SERIAL7_PROTOCOL 23` (RC input) |
| PB0, PB1 | motor 1, 2 | TIM3 CH3, CH4 | ESC connector | output 1 bidirectional DShot |
| PA0, PA1 | motor 3, 4 | TIM2 CH1, CH2 | ESC connector | output 3 bidirectional DShot |
| PA8 | serial LED | TIM1 CH1 | pad | WS2812 strip |
| PC8 to PC11, PC12, PD2 | D0 to D3, CK, CMD | SDMMC1 | microSD socket | 4-bit |

Every motor output has a 220 Ω series resistor (D13).

**Free pins kept for later:** SPI2 (PB12 to PB15), SPI3 (PB3 to PB5), PD4, PE2, PD10, PD11, PD14, PD15, PE5, PE6, PE15, PA4, PA7, PB2, PC2 to PC5, PC14, and the pins freed later (see the end of this page).

## Connectors and pads

![Pinout of the board: names of all connector pins on the top side and of the wire pads on the bottom side](../assets/pinout.png)

*TX and RX are named from this board's side: its TX goes to the other device's RX.*

Pin 1 first. All ports use 3.3 V signals.

| Port | Type | Pins in order |
| --- | --- | --- |
| ESC | JST SH 1.0 mm, 8-pin | battery +, GND, current sense (PC1), telemetry in (PE0), motor 1 to 4 (PB0, PB1, PA0, PA1). Check the order against your ESC's cable before plugging in |
| TELEM1 | JST GH 1.25 mm, 6-pin | 5 V, TX (PE8), RX (PE7), CTS (PE10), RTS (PE9), GND, the Pixhawk DS-009 order |
| GPS1 | JST GH 1.25 mm, 6-pin | 5 V, TX (PD5), RX (PD6), SCL (PB6), SDA (PB7), GND, the Pixhawk DS-009 order |
| USB | USB-C | 5 V, D+ (PA12), D- (PA11), two 5.1 kΩ resistors that ask the host for 5 V |
| microSD | push-push socket | 4-bit SDMMC1 |
| `B+`, `GND` (top) | solder pads | battery, 6.0 to 25.2 V. For 2S and 3S packs use these and not the ESC connector (D38) |
| `TX7`, `RX7` | solder pads | radio receiver, SERIAL7 (PC6, PC7) |
| `TX2`, `RX2` | solder pads | second telemetry or companion computer, SERIAL2 (PA9, PA10) |
| `TX4`, `RX4` | solder pads | second GPS, SERIAL4 (PD8, PD9) |
| `LED` | solder pad | serial LED strip (PA8) |
| `5V`, `GND` (two pairs) | solder pads | 5 V for the devices above |
| `DIO`, `CLK`, `NRST`, `3V3`, `GND` | test pads | debug probe |
| `BOOT0` | test pad | tie to 3.3 V at power-up for the USB bootloader |

## Checking the DMA plan with the ArduPilot build

ArduPilot's build reads `hwdef.dat` and assigns DMA streams itself (`dma_resolver.py`). If the motor timers, SPI buses and UARTs ask for more streams than exist, it does not stop: it writes "The following peripherals can't be resolved for DMA" into the generated `hwdef.h`. `scripts/check_hwdef.py` runs ArduPilot's processor at a pinned commit on this board's files and fails on that line; it also checks that the IMU buses and motor timers have their own streams. Result: pass (`reports/firmware/hwdef_check.md`). It runs in CI on every push. The Firmware workflow then builds the bootloader and Copter for this board ([result](../reports/firmware/firmware_build.md)).

**Change, 18 Nov 2026 (DECISIONS D31):** the CAN port (PD0, PD1, PD3), motor outputs 5 to 8 (PA2, PA3, PD12, PD13) and the buzzer (PA15) were removed to keep the board on 4 layers at the lowest cost. Those pins are now free; the serial LED output on PA8 became PWM 5. ArduPilot's DMA check still passes (`reports/firmware/hwdef_check.md`).
