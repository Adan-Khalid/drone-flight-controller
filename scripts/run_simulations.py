"""Simulate three circuits with KiCad's own simulator and compare them with the calculations.

KiCad ships ngspice as a library; this script loads that library and runs the circuits in sim/.
Expected values come from reports/design_calcs.json. The part values in sim/ are the ones on the
board (checked by tests/test_simulations.py).

Usage:
    uv run python scripts/run_simulations.py              # simulate, compare, draw the figure
    python3 scripts/run_simulations.py --no-figure        # standard library only

Writes reports/sim/*.csv, reports/sim/comparison.md and reports/figures/simulations.png.
Exits with 1 when a result is more than 2 % (or 0.2 dB) from the calculation.
"""

from __future__ import annotations

import argparse
import csv
import ctypes as ct
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "sim"
OUT = ROOT / "reports" / "sim"
FIGURE = ROOT / "reports" / "figures" / "simulations.png"
EXPECTED = ROOT / "reports" / "design_calcs.json"

TOLERANCE = 0.02        # relative, for volts, seconds and hertz
TOLERANCE_DB = 0.2      # for gains
LOADS_PF = (20, 50, 100, 200, 500)          # cable and ESC input capacitance to try
REAL_CAP = {"LS": 1e-9, "RS": 5e-3}         # assumed: 1 nH and 5 mohm for a 10 uF ceramic part


# ----------------------------------------------------------------------------- ngspice library
class Complex(ct.Structure):
    _fields_ = [("re", ct.c_double), ("im", ct.c_double)]


class VectorInfo(ct.Structure):
    _fields_ = [("name", ct.c_char_p), ("type", ct.c_int), ("flags", ct.c_short),
                ("real", ct.POINTER(ct.c_double)), ("comp", ct.POINTER(Complex)),
                ("length", ct.c_int)]


class Simulator:
    """The few calls of ngspice's shared-library interface that these circuits need."""

    def __init__(self):
        self.log: list[str] = []
        self.lib = self._load()
        text = ct.CFUNCTYPE(ct.c_int, ct.c_char_p, ct.c_int, ct.c_void_p)
        stop = ct.CFUNCTYPE(ct.c_int, ct.c_int, ct.c_bool, ct.c_bool, ct.c_int, ct.c_void_p)
        self._calls = (text(self._say), text(lambda *_: 0), stop(lambda *_: 0))   # keep them alive
        self.lib.ngGet_Vec_Info.restype = ct.POINTER(VectorInfo)
        self.lib.ngGet_Vec_Info.argtypes = [ct.c_char_p]
        self.lib.ngSpice_Command.argtypes = [ct.c_char_p]
        self.lib.ngSpice_Init(*self._calls, None, None, None, None)
        self.command("version -s")

    @staticmethod
    def _load():
        names = ["libngspice.so.0", "libngspice.so", "libngspice.0.dylib"]
        if sys.platform == "win32":
            default = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0"
            folder = Path(os.environ.get("KICAD_DIR", default)) / "bin"
            if folder.is_dir():
                os.add_dll_directory(str(folder))
            names = [str(folder / "ngspice.dll")]
        for name in names:
            try:
                return ct.CDLL(name)
            except OSError:
                continue
        raise SystemExit("KiCad's ngspice library not found; set KICAD_DIR to the KiCad folder")

    def _say(self, message, _id, _user):
        self.log.append(message.decode(errors="replace"))
        return 0

    def command(self, text: str):
        start = len(self.log)
        if self.lib.ngSpice_Command(text.encode()):
            raise SystemExit(f"ngspice refused '{text}':\n" + "\n".join(self.log[start:]))

    def load(self, path: Path) -> list[str]:
        """Load a circuit; return its analysis lines, which are run one by one."""
        lines = path.read_text(encoding="utf-8").splitlines()
        runs = [ln[1:] for ln in lines if ln.lower().startswith((".tran", ".ac"))]
        circuit = [ln for ln in lines if ln[1:] not in runs]
        array = (ct.c_char_p * (len(circuit) + 1))(*[ln.encode() for ln in circuit], None)
        if self.lib.ngSpice_Circ(array):
            raise SystemExit(f"ngspice could not read {path.name}:\n" + "\n".join(self.log[-10:]))
        return runs

    def vector(self, name: str) -> list:
        info = self.lib.ngGet_Vec_Info(name.encode())
        if not info:
            raise SystemExit(f"no signal called {name}")
        v = info.contents
        if v.comp:
            return [complex(v.comp[i].re, v.comp[i].im) for i in range(v.length)]
        return [v.real[i] for i in range(v.length)]

    def version(self) -> str:
        words = " ".join(self.log).replace("stdout", "").split()
        return next((w for w in words if w.startswith("ngspice-")), "ngspice")


# ----------------------------------------------------------------------------- reading results
def value_at(xs, ys, x):
    """Linear interpolation."""
    for i in range(1, len(xs)):
        if xs[i] >= x:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    raise ValueError(f"{x} is outside the simulated range")


def crossing(xs, ys, level):
    """First x where the curve passes a level, rising or falling."""
    for i in range(1, len(ys)):
        if (ys[i - 1] - level) * (ys[i] - level) <= 0 and ys[i] != ys[i - 1]:
            return xs[i - 1] + (xs[i] - xs[i - 1]) * (level - ys[i - 1]) / (ys[i] - ys[i - 1])
    raise ValueError(f"the curve never reaches {level}")


def decibels(values):
    return [20 * math.log10(abs(v)) for v in values]


def save(name, header, *columns):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows([f"{v:.6g}" for v in row] for row in zip(*columns, strict=True))


# ----------------------------------------------------------------------------- the three circuits
def battery_divider(sim, want):
    tran, ac = sim.load(SIM / "battery_divider.cir")
    delay = 1e-3
    sim.command(tran)
    t, vin, v = (sim.vector(n) for n in ("time", "v(vbat)", "v(vbat_sense)"))
    save("battery_divider_step", ("time_s", "vbat_v", "vbat_sense_v"), t, vin, v)
    final = want["v_pin_final"]
    rows = [
        ("Settled pin voltage", "V", final, max(v)),
        ("Pin voltage 0.938 ms after the step", "V", want["v_pin_after_one_tau"],
         value_at(t, v, delay + want["tau_ms"] * 1e-3)),
        ("Settling time to 1 %", "ms", want["settle_1pct_ms"],
         (crossing(t, v, 0.99 * final) - delay) * 1e3),
    ]
    step = (t, v)
    sim.command(ac)
    f = [abs(x) for x in sim.vector("frequency")]
    gain = decibels(sim.vector("v(vbat_sense)"))
    save("battery_divider_ac", ("frequency_hz", "gain_db"), f, gain)
    rows += [
        ("Gain at low frequency", "dB", want["dc_gain_db"], gain[0]),
        ("Frequency where the gain is 3 dB lower", "Hz", want["cutoff_hz"],
         crossing(f, gain, gain[0] - 10 * math.log10(2))),
    ]
    return rows, step


def sensor_filter(sim, want):
    (ac,) = sim.load(SIM / "sensor_filter.cir")
    sim.command(ac)
    f = [abs(x) for x in sim.vector("frequency")]
    ideal = decibels(sim.vector("v(ldo_in)"))
    for part, value in REAL_CAP.items():
        sim.command(f"alter {part} = {value}")
    sim.command(ac)
    real = decibels(sim.vector("v(ldo_in)"))
    save("sensor_filter_ac", ("frequency_hz", "gain_ideal_db", "gain_real_capacitor_db"),
         f, ideal, real)
    rows = [("Corner frequency", "Hz", want["cutoff_hz"], crossing(f, ideal, -10 * math.log10(2)))]
    extra = []
    for label, gain in want["attenuation_db"].items():
        hz = float(label.split()[0]) * 1e6
        rows.append((f"Gain at {label}", "dB", gain, value_at(f, ideal, hz)))
        extra.append((label, value_at(f, real, hz)))
    return rows, (f, ideal, real), extra


def motor_edge(sim, want):
    (tran,) = sim.load(SIM / "motor_edge.cir")
    curves, sweep, rows = {}, [], []
    for pf in LOADS_PF:
        sim.command(f"alter CLOAD = {pf}p")
        sim.command(tran)
        t, v = sim.vector("time"), sim.vector("v(esc_in)")
        rise = (crossing(t, v, 0.9 * 3.3) - crossing(t, v, 0.1 * 3.3)) * 1e9
        curves[pf] = (t, v)
        sweep.append((pf, rise, 100 * rise / want["bit_ns"], 100 * max(v) / 3.3))
        if pf == want["c_load_pf"]:
            save("motor_edge", ("time_s", "esc_in_v"), t, v)
            rows = [("Rise time, 10 to 90 %", "ns", want["rise_10_90_ns"], rise),
                    ("Settling time to 1 %", "ns", want["settle_1pct_ns"],
                     crossing(t, v, 0.99 * 3.3) * 1e9)]
    return rows, curves, sweep


# ----------------------------------------------------------------------------- output
def compare(rows):
    """Table lines and the number of results outside the tolerance."""
    lines, failed = [], 0
    for what, unit, want, got in rows:
        diff = got - want
        ok = abs(diff) <= (TOLERANCE_DB if unit == "dB" else TOLERANCE * abs(want))
        shown = f"{diff:+.2f} dB" if unit == "dB" else f"{100 * diff / want:+.2f} %"
        failed += not ok
        lines.append(f"| {what} | {want:.4g} {unit} | {got:.4g} {unit} | {shown} | "
                     f"{'yes' if ok else '**no**'} |")
    return lines, failed


def report(sim, results, real_cap, sweep):
    head = ["| Check | Calculated | Simulated | Difference | Agrees |",
            "| --- | --- | --- | --- | --- |"]
    out = ["# Circuit simulations", "",
           f"Generated by `scripts/run_simulations.py` with {sim.version()}, the simulator inside "
           "KiCad 10. Calculated values are from `reports/design_calcs.json`. Agrees means within "
           f"{TOLERANCE * 100:.0f} %, or within {TOLERANCE_DB} dB for gains.", ""]
    total = bad = 0
    for title, rows in results:
        lines, failed = compare(rows)
        total, bad = total + len(rows), bad + failed
        out += [f"## {title}", "", *head, *lines, ""]
        if title.startswith("Sensor"):
            nh, mohm = REAL_CAP["LS"] * 1e9, REAL_CAP["RS"] * 1e3
            gains = ", ".join(f"{db:.1f} dB at {label}" for label, db in real_cap)
            out += [f"With an assumed {nh:.0f} nH and {mohm:.0f} mΩ inside the capacitor "
                    f"instead of an ideal one: {gains}.", ""]
        if title.startswith("Motor"):
            out += ["Rise time for other loads (cable and ESC input):", "",
                    "| Load | Rise time | Share of one DShot600 bit | Pulse height reached |",
                    "| --- | --- | --- | --- |"]
            out += [f"| {pf} pF | {ns:.1f} ns | {share:.1f} % | {top:.1f} % |"
                    for pf, ns, share, top in sweep] + [""]
    out += [f"**{total - bad} of {total} checks agree.**", "",
            "These are ideal parts apart from the lines that say otherwise. They check the "
            "calculations, not the finished board."]
    (OUT / "comparison.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(out))
    return bad


def draw(step, filt, curves, want):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.style.use(ROOT / "assets" / "style.mplstyle")
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(13, 4), layout="constrained")

    t, v = step
    a.plot([x * 1e3 - 1 for x in t], v, lw=2)
    final = want["battery_step"]["v_pin_final"]
    a.axhline(final, color="#666666", lw=1, ls="--")
    a.text(8.9, final + 0.03, f"calculated: {final:.3f} V", ha="right", va="bottom", fontsize=9)
    a.set(title="Battery voltage at the processor pin", xlabel="Time after a 26.7 V step (ms)",
          ylabel="Pin voltage (V)", xlim=(-0.5, 9), ylim=(0, 1.9))

    f, ideal, real = filt
    b.semilogx(f, ideal, lw=2, label="ideal capacitor")
    b.semilogx(f, real, lw=2, ls="--", label="with 1 nH and 5 mΩ (assumed)")
    marks = want["sensor_filter"]["attenuation_db"]
    b.plot([float(k.split()[0]) * 1e6 for k in marks], list(marks.values()), "o", ms=6,
           color="#222222", label="calculated at the two\nregulator frequencies")
    b.set(title="Sensor supply filter", xlabel="Frequency (Hz)", ylabel="Gain (dB)", ylim=(-85, 5))
    b.legend(loc="lower left")

    shades = {20: "#9ecae1", 50: "#6baed6", 100: "#0072B2", 200: "#E69F00", 500: "#D55E00"}
    for pf, (t, v) in curves.items():
        c.plot([x * 1e6 for x in t], v, lw=2, color=shades[pf], label=f"{pf} pF")
    c.axvline(want["motor_output"]["bit_ns"] / 1000, color="#666666", lw=1, ls="--")
    c.text(1.64, 1.65, "end of the bit", rotation=90, ha="right", va="center", fontsize=9)
    c.set(title="DShot600 pulse at the ESC", xlabel="Time (µs)", ylabel="Voltage (V)",
          xlim=(0, 1.7))
    c.legend(title="cable and ESC input", title_fontsize=9, loc="center",
             bbox_to_anchor=(0.7, 0.62))
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE)


def main():
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--no-figure", action="store_true",
                      help="skip the plot (no matplotlib needed)")
    opts = args.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    want = json.loads(EXPECTED.read_text(encoding="utf-8"))["simulation_targets"]
    sim = Simulator()
    rows_a, step = battery_divider(sim, want["battery_step"])
    rows_b, filt, real_cap = sensor_filter(sim, want["sensor_filter"])
    rows_c, curves, sweep = motor_edge(sim, want["motor_output"])
    bad = report(sim, [("Battery voltage divider", rows_a), ("Sensor supply filter", rows_b),
                       ("Motor output edge", rows_c)], real_cap, sweep)
    if not opts.no_figure:
        draw(step, filt, curves, want)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
