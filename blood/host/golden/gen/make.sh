#!/bin/sh
# Writes cases.json from rigd's own sources: make.sh SCRATCH_DIR OUT.json
# or runs a plugin on rigd's own hosts: make.sh SCRATCH_DIR clap FILE.clap, make.sh SCRATCH_DIR lv2 SLOT_JSON
# RELEASE=1 builds it optimized. Each module is copied into a scratch crate with a few lines added at its end, so that the golden code can reach
# its private parts. Nothing opens an audio device or a MIDI port.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rig=$(cd "$here/../../../../rig-host" && pwd)
mkdir -p "$1/gen/src"
set -- "$(cd "$1" && pwd)" "$2" ${3+"$3"}
cp "$rig/Cargo.toml" "$rig/Cargo.lock" "$1/gen/"
cp "$rig"/src/*.rs "$1/gen/src/"
cp -r "$rig/src/fx" "$1/gen/src/" 2>/dev/null || true
[ -f "$rig/build.rs" ] && cp "$rig/build.rs" "$1/gen/"
for m in ears blood rig clap; do cat "$here/$m.add.rs" >> "$1/gen/src/$m.rs"; done
sed -i 's/^fn main() .*{$/mod golden;\nmod plugins;\nfn main() -> Result<()> { golden::run() }\n#[allow(dead_code)]\nfn rigd_main() -> Result<()> {/' "$1/gen/src/main.rs"
# `render` for comparing: GOLDEN_LIVE leaves the gates to the controls, and GOLDEN_SETTLE gives TONE3000 1.5 s to load a
# preset after each Program Change, so that a render repeats
sed -i -e 's/Some(true)); \/\/ offline it always.*/if std::env::var_os("GOLDEN_LIVE").is_some() { None } else { Some(true) });/' \
    -e 's/^\( *\)bus_process(&mut fx, &mut bus, bl, br, src);/&\n\1if std::mem::take(\&mut loads) \&\& std::env::var_os("GOLDEN_SETTLE").is_some() { std::thread::sleep(Duration::from_millis(1500)); }/' \
    -e 's/^\( *\)while let Some(e) = later.next_if.*/&\n\1    loads |= matches!(\&e.what, What::Midi(m) if m[0] \& 0xF0 == 0xC0);/' \
    -e 's/^\( *\)let mut later = midi.*/&\n\1let mut loads = false;/' "$1/gen/src/main.rs"
cp "$here/golden.rs" "$here/plugins.rs" "$1/gen/src/"
cd "$1/gen"
CARGO_NET_OFFLINE=true CARGO_PROFILE_DEV_DEBUG=0 nice -n 19 "${CARGO:-$HOME/.cargo/bin/cargo}" build --offline --quiet -j 2 ${RELEASE:+--release}
"$1/gen/target/$([ -n "${RELEASE-}" ] && echo release || echo debug)/rigd" "$2" ${3+"$3"}
