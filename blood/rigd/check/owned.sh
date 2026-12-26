#!/bin/bash
# Runs main.blood's question on an audio server of its own, without devices: bash owned.sh CHECK SCRATCH
set -eu
check=$(realpath "$1") dir=$(mktemp -d "$2/owned.XXXXXX") server=; trap 'kill $server 2>/dev/null || true' EXIT
. "$(dirname "$0")/../../audio/private.sh"
timeout 8 "$check"
