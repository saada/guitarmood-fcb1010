#!/bin/bash
# shell/side/guard.sh GUARD: the guard program with a fake GuitarMood and a fake rig, both plain `sleep`s of this script.
# Each case ends with whether the fake rig is still there. Prints "N wrong of 6".
set -u
GUARD=$(realpath "$1")
T=$(mktemp -d /dev/shm/blood-guard.XXXXXX)
wrong=0
cleanup() { for f in "$T"/*/rig "$T"/*/mood; do [ -s "$f" ] && kill -9 "$(cat "$f")" 2>/dev/null; done; rm -rf "$T"; }
trap cleanup EXIT

# The stop command, for one rig by its own pid: what `rigd`'s unit gets in the real program.
cat >"$T/stop" <<'X'
#!/bin/bash
echo stop >>"$1/stops"
[ -s "$1/rig" ] && kill "$(cat "$1/rig")" 2>/dev/null
exit 0
X
# A fake GuitarMood: starts the guard holding its stdin, then the rig ($2 seconds late, by something that outlives it), then
# does what $3 says.
cat >"$T/mood" <<'X'
#!/bin/bash
exec 9> >(exec setsid "$GUARD" "$T/stop" "$1"; )
echo $! >"$1/guard"
setsid bash -c 'sleep "$2"; echo $$ >"$1/rig"; exec sleep 60' - "$1" "$2" 9>&- >/dev/null 2>&1 &
sleep 0.3
[ "$3" = ok ] && echo ok >&9
[ "$3" = half ] && printf o >&9
touch "$1/ready"
exec sleep 60
X
chmod +x "$T/stop" "$T/mood"
export GUARD T

# case NAME LATE SAYS SIGNAL WANT
case_() {
    local d="$T/$1" want=$5 got i
    mkdir "$d"
    "$T/mood" "$d" "$2" "$3" 2>/dev/null &
    echo $! >"$d/mood"
    for i in $(seq 50); do [ -e "$d/ready" ] && break; sleep 0.1; done
    if [ "$4" = both ]; then
        # as a closing terminal does it: the guard gets the signal too
        kill -TERM "$(cat "$d/guard")"
        kill -INT "$(cat "$d/guard")"
        sleep 0.2
    fi
    kill -9 "$(cat "$d/mood")"
    wait "$(cat "$d/mood")" 2>/dev/null
    sleep 3
    if kill -0 "$(cat "$d/rig")" 2>/dev/null; then got=on; else got=gone; fi
    if [ "$got" != "$want" ]; then wrong=$((wrong + 1)); echo "$1: the rig is $got, not $want"; fi
    if kill -0 "$(cat "$d/guard")" 2>/dev/null; then wrong=$((wrong + 1)); echo "$1: the guard is still there"; kill -9 "$(cat "$d/guard")"; fi
}
case_ killed 0 "" kill gone
case_ up 0 ok kill on
case_ late 1.4 "" kill gone
case_ half 0 half kill gone
case_ signals 0 "" both gone
case_ up-signals 0 ok kill on
echo "$wrong wrong of 6"
[ "$wrong" = 0 ]
