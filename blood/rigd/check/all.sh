#!/bin/bash
# Everything that needs a quiet laptop, at the rig's own block size: PYTHON=... bash all.sh SCRATCH. About 22 minutes: the timing of both,
# the CPU of both on the same processors (the slow ones with three amps, then one fast and one slow with one amp), and five
# minutes of each. Every step runs, and says for itself whether it kept its limits. A step waits up to 5 minutes for a load under 3.
here=$(cd "$(dirname "$0")" && pwd) bad=0
step() {
    echo "=== $1"; shift
    for _ in $(seq 60); do
        "$@" && return
        code=$?
        [ $code = 2 ] || { bad=1; return; }
        sleep 5
    done
    echo "not measured: never quiet"; bad=1
}
step "timing, three amps" bash "$here/quiet.sh" "$1"
step "CPU, three amps on processors 4-11" env CPUS=4-11 bash "$here/quiet.sh" "$1"
step "CPU, one amp on processor 2 (fast)" env CPUS=2 CONFIG=clean bash "$here/quiet.sh" "$1"
step "CPU, one amp on processor 4 (slow)" env CPUS=4 CONFIG=clean bash "$here/quiet.sh" "$1"
step "five minutes, Blood" bash "$here/endure.sh" "$1" blood
step "five minutes, Rust" bash "$here/endure.sh" "$1" rust
exit $bad
