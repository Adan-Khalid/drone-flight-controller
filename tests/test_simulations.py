"""The simulated circuits use the part values that are on the board."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware" / "gen"))

import circuit  # noqa: E402

ON_BOARD = {p.ref: p.value.removesuffix("F") for p in circuit.PARTS}
SIMULATED = {
    "battery_divider": {"R9", "R10", "C19"},
    "sensor_filter": {"R8", "C16"},
    "motor_edge": {"R27"},
}


@pytest.mark.parametrize("name", SIMULATED)
def test_values_match_the_board(name):
    text = (ROOT / "sim" / f"{name}.cir").read_text(encoding="utf-8")
    values = dict(re.findall(r"^([RC]\d+) \S+ \S+ (\S+)$", text, flags=re.M))
    assert set(values) == SIMULATED[name]
    assert values == {ref: ON_BOARD[ref] for ref in values}


def test_committed_report_agrees():
    report = (ROOT / "reports" / "sim" / "comparison.md").read_text(encoding="utf-8")
    good, total = re.search(r"\*\*(\d+) of (\d+) checks agree", report).groups()
    assert good == total == "10"
