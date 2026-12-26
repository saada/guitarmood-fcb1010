#!/bin/sh
# Starts the Blood rigd, or the Rust one when that Blood build can't be trusted: blood-host.sh BLOOD_RIGD RUST_RIGD CONFIG.
# (`qtractor_rig.py host blood`; experiments D135.)
#
# The rule of the Blood libraries (src/watch.rs): a note beside the config names the build before it starts, and the build takes
# it away when it's asked to stop. If the note is there at the start, that build's last run crashed, hung or never got going, and
# the Rust rigd plays. A new build gets a new chance, and so does `qtractor_rig.py host blood`, which deletes the note.
blood=$1 rust=$2 config=$3
note=$(dirname "$config")/blood-rigd-in-use
if [ ! -x "$blood" ]; then
    echo "rigd: the Blood rigd isn't built: the Rust rigd plays" >&2
    exec "$rust" run "$config"
fi
build=$(sha256sum <"$blood")
if [ "$(cat "$note" 2>/dev/null)" = "$build" ]; then
    echo "rigd: the last run of this Blood rigd died: the Rust rigd plays. To try it again: qtractor_rig.py host blood" >&2
    exec "$rust" run "$config"
fi
if ! echo "$build" >"$note"; then
    echo "rigd: can't write $note: the Rust rigd plays" >&2
    exec "$rust" run "$config"
fi
RIGD_NOTE=$note exec "$blood" run "$config"
