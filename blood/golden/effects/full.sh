#!/bin/bash
# Everything quick.sh leaves out, some minutes long: each effect and knob alone (d126), the owner's presets with their reverbs
# (d130, their exported config is read), the shifter, tuner and onsets alone, and whole renders at three tunings. full.sh SCRATCH
# Needs cargo, numpy and soundfile. Each part refuses while the rig runs.
set -eu
cd "$(dirname "$(realpath "$0")")/../../.."
export PATH=$HOME/.cargo/bin:$PATH
d=$(realpath "$1") rigd=${RIGD:-$PWD/rig-host/target/release/rigd}
for p in rigfx dsp; do (cd blood && "$BLOOD" build $p --release --emit cdylib -o "$d/lib$p.so" >"$d/build" 2>&1) || { cat "$d/build"; exit 1; }; done
printf '#!/bin/sh\nRIGD_FX_LIB=%s exec %s "$@"\n' "$d/librigfx.so" "$rigd" >"$d/blood-rigd"
chmod +x "$d/blood-rigd"
bad=0
part() { local name=$1; shift; mkdir -p "$d/$name"; "$@" >"$d/$name.txt" 2>"$d/$name.err" && ! grep -q 'FAIL' "$d/$name.txt" || { bad=1; tail -qn 5 "$d/$name.txt" "$d/$name.err"; }; echo "$name: $(tail -n 1 "$d/$name.txt")"; }
with="uv run --offline --no-project --with numpy --with soundfile python"
d126() { "$@" >&2 || true; python3 -I blood/golden/effects/fx_limits.py "$d/d126.csv"; }  # its own verdict is older than D130's limit
part d126 d126 $with experiments/d126/parity.py "$rigd" "$d/blood-rigd" "$d/d126" "$d/d126.csv"
part d130 $with experiments/d130/reverb.py "$rigd" "$d/blood-rigd" "$d/d130" "$d/d130.csv"
part dsp env CARGO_TARGET_DIR="$PWD/rig-host/target/dsp-parity" cargo run --release --offline --quiet --manifest-path blood/dsp/parity/Cargo.toml -- "$d/libdsp.so"
part renders $with blood/dsp/parity/rigd.py "$rigd" "$d/libdsp.so" "$d/renders"
exit $bad
