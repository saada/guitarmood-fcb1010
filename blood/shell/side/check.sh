#!/bin/bash
# For check-all, whose `tool` this uses: builds the guard into the folder it is given and runs guard.sh on it.
set -u
tool "$1/build" build shell.guard.main -o "$1/guard" || { cat "$1/build"; exit 1; }
"$(dirname "$0")/guard.sh" "$1/guard" 2>/dev/null
