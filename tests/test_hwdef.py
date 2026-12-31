"""Every pin in the ArduPilot board files goes to the matching net of the circuit."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
import circuit  # noqa: E402

BOARD = ROOT / "firmware" / "hwdef" / "DroneFC-H743"

# name in the board file: net in the schematic. None means the pin is not wired on this board.
NETS = {
    "OTG_FS_DM": "USB_DM", "OTG_FS_DP": "USB_DP", "JTMS-SWDIO": "SWDIO", "JTCK-SWCLK": "SWCLK",
    "SPI1_SCK": "IMU1_SCK", "SPI1_MISO": "IMU1_MISO", "SPI1_MOSI": "IMU1_MOSI",
    "IMU1_CS": "IMU1_CS",
    "SPI4_SCK": "IMU2_SCK", "SPI4_MISO": "IMU2_MISO", "SPI4_MOSI": "IMU2_MOSI",
    "BMI088_A_CS": "IMU2_ACS", "BMI088_G_CS": "IMU2_GCS",
    "I2C2_SCL": "I2C2_SCL", "I2C2_SDA": "I2C2_SDA", "I2C1_SCL": "I2C1_SCL", "I2C1_SDA": "I2C1_SDA",
    "BATT_VOLTAGE_SENS": "VBAT_SENSE", "BATT_CURRENT_SENS": "ESC_CUR_SENSE",
    "LED0": "LED0", "LED1": "LED1", "LED_BOOTLOADER": "LED0",
    "UART7_RX": "TEL1_RX", "UART7_TX": "TEL1_TX", "UART7_CTS": "TEL1_CTS", "UART7_RTS": "TEL1_RTS",
    "USART1_RX": "TEL2_RX", "USART1_TX": "TEL2_TX", "USART2_RX": "GPS1_RX", "USART2_TX": "GPS1_TX",
    "USART3_RX": "GPS2_RX", "USART3_TX": "GPS2_TX", "USART6_RX": "RC_RX", "USART6_TX": "RC_TX",
    "UART8_RX": "ESC_TLM", "UART8_TX": None, "UART4_TX": None, "UART4_RX": None,
    "TIM3_CH3": "M1", "TIM3_CH4": "M2", "TIM2_CH1": "M3", "TIM2_CH2": "M4", "TIM1_CH1": "LED_DATA",
    "SDMMC1_D0": "SD_D0", "SDMMC1_D1": "SD_D1", "SDMMC1_D2": "SD_D2", "SDMMC1_D3": "SD_D3",
    "SDMMC1_CK": "SD_CK", "SDMMC1_CMD": "SD_CMD",
}


def board_pins(name):
    lines = (BOARD / name).read_text(encoding="utf-8").splitlines()
    return dict(m.groups() for line in lines if (m := re.match(r"(P[A-E]\d+)\s+(\S+)", line)))


@pytest.mark.parametrize("name", ["hwdef.dat", "hwdef-bl.dat"])
def test_board_file_pins_match_the_circuit(name):
    pins, wired = board_pins(name), circuit.PINMAP
    assert len(pins) > 10
    wrong = {pin: (label, wired.get(pin)) for pin, label in pins.items()
             if wired.get(pin) != NETS[label]}
    assert not wrong


def test_every_wired_processor_pin_is_in_the_board_file():
    assert set(circuit.PINMAP) <= set(board_pins("hwdef.dat"))
