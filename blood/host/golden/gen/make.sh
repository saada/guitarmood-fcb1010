#!/bin/sh
# Writes cases.json from rigd's own sources: make.sh SCRATCH_DIR OUT.json
# Each module is copied into a scratch crate with a few lines added at its end, so that the golden code can reach
# its private parts. Nothing opens an audio device or a MIDI port.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rig=$(cd "$here/../../../../rig-host" && pwd)
mkdir -p "$1/gen/src"
cp "$rig/Cargo.toml" "$rig/Cargo.lock" "$1/gen/"
cp "$rig"/src/*.rs "$1/gen/src/"
cp -r "$rig/src/fx" "$1/gen/src/" 2>/dev/null || true
[ -f "$rig/build.rs" ] && cp "$rig/build.rs" "$1/gen/"
for m in ears detect rig; do cat "$here/$m.add.rs" >> "$1/gen/src/$m.rs"; done
sed -i 's/^fn main() .*{$/#[path = "golden.rs"] mod golden;\nfn main() -> Result<()> { golden::run() }\n#[allow(dead_code)]\nfn rigd_main() -> Result<()> {/' "$1/gen/src/main.rs"
cp "$here/golden.rs" "$1/gen/src/"
cd "$1/gen"
CARGO_NET_OFFLINE=true CARGO_PROFILE_DEV_DEBUG=0 nice -n 19 "${CARGO:-$HOME/.cargo/bin/cargo}" run --offline --quiet -j 2 -- "$2"
