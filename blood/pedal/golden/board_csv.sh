#!/bin/sh
# rigs/board.csv is rig.py's board, as long as both are here.
exec python3 "$(dirname "$0")/board_csv.py" --check
