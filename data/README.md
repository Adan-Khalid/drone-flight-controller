# Data

No dataset is used and nothing is downloaded. The only data so far comes from the simulations: KiCad's simulator (ngspice) runs the circuits in `sim/` through `scripts/run_simulations.py`, and the results go to `reports/sim/` and `reports/figures/`.

If a board is built, its flight logs and oscilloscope captures would go to `data/raw/`, which is not in git. Logs can contain GPS positions, so those are removed before a log is shared.
