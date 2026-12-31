#!/usr/bin/env bash
# Build, route and finish the board, then run KiCad's checks. Takes a few minutes.
# Usage, from the repo root: bash hardware/gen/make_board.sh [routing rounds]
set -euo pipefail
kicad="${KICAD_DIR:-${LOCALAPPDATA:-}/Programs/KiCad/10.0}"
py="$kicad/bin/python.exe"
[ -x "$py" ] || py=python3
export PATH="$PATH:$kicad/bin"
"$py" hardware/gen/build_board.py
"$py" hardware/gen/route_board.py "${1:-120}"
"$py" hardware/gen/finish_board.py
bash scripts/kicad_checks.sh
