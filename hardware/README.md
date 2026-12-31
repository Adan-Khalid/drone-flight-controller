# Hardware

| Folder | Contents |
| --- | --- |
| `kicad/` | KiCad 10 project: root schematic and four sheets (power, processor, sensors and storage, connectors), and the project library (`lib/`: symbols and footprints for the LT8641, ICM-45686 and DPS368, a tri-state BMI088 symbol, and a NexFET footprint with a trimmed gate pad) |
| `gen/` | Scripts that generate and check the KiCad files from one circuit description |
| `fab/` | Files for the board house: Gerbers, drill files, parts list and part positions |

## How the design is built

| Step | Script | Output |
| --- | --- | --- |
| Project symbols and footprints | `gen/symbols.py`, `gen/footprints.py` | `kicad/lib/` |
| Circuit: every part, value, footprint, LCSC number and pin net | `gen/circuit.py` | (input to the next steps) |
| Schematic | `gen/build_schematic.py`, with the wired power blocks from `gen/drawings.py` | `kicad/*.kicad_sch` |
| Pin-by-pin check against KiCad's own netlist | `gen/check_netlist.py` | `reports/hardware/netlist_check.md` |
| Placement, rules, stack-up, outline | `gen/build_board.py` (KiCad's Python) | `kicad/dronefc.kicad_pcb`, `reports/hardware/placement.md` |
| Hand-drawn copper: power, crystal, USB, processor supply pins | `gen/copper.py`, called by `build_board.py` | same board file |
| Routing of the other nets | `gen/route_board.py` (KiCad's Python), `gen/router.cpp` | routed board |
| Ground pours, stitching vias, screw areas, printed names | `gen/finish_board.py` (KiCad's Python) | finished board |
| Measurements on the finished board | `gen/check_layout.py` (KiCad's Python) | `reports/hardware/layout_check.md` |
| Files for the board house (parts list from `scripts/bom_cost.py`, run first) | `gen/export_fab.py` (KiCad's Python) | `fab/` |

`scripts/kicad_checks.sh` runs KiCad's electrical rules check (ERC) on every push, and the design rules check (DRC) with it. `gen/make_board.sh` runs placement, routing, finishing and both checks in one go, in about 5 minutes.

**Board layout status:** finished as a design, not built. The rules behind it are in [docs/LAYOUT_PLAN.md](../docs/LAYOUT_PLAN.md) and the self-review with its open points in [docs/DESIGN_REVIEW.md](../docs/DESIGN_REVIEW.md).

## 3D models

The 3D models of the LT8641, ICM-45686, DPS368 and the USB-C socket come from LCSC's EasyEDA library and are not in this repo. To see them in KiCad's 3D viewer, fetch them with easyeda2kicad (a dev dependency) into `.cache/easyeda/` and run `uv run python hardware/gen/footprints.py`, which copies them into `kicad/lib/dronefc.3dshapes/`:

```bash
uv run easyeda2kicad --3d --lcsc_id=C462660 --output .cache/easyeda/jlc
uv run easyeda2kicad --3d --lcsc_id=C22459454 --output .cache/easyeda/jlc
uv run easyeda2kicad --3d --lcsc_id=C3232508 --output .cache/easyeda/jlc
uv run easyeda2kicad --3d --lcsc_id=C165948 --output .cache/easyeda/jlc
uv run python hardware/gen/footprints.py
```
