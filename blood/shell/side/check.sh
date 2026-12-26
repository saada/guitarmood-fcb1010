#!/bin/bash
# For check-all: builds the guard into the folder it is given and runs guard.sh on it.
set -eu
"$BLOOD" build shell.guard.main -o "$1/guard" >"$1/build" 2>&1 || { cat "$1/build"; exit 1; }
"$(dirname "$0")/guard.sh" "$1/guard" 2>/dev/null
