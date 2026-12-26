#!/bin/bash
# How `rigd run` ends when it's asked to, again and again, with around it what the owner's rig has and live.sh hasn't: a session
# manager, the silence watch's two taps, someone at the ears, and messages from a router. In the box, from stops.sh.
# A line a stop: how long it took, how it ended, and what was going on. One that takes over LIMIT seconds (4) hangs: its threads'
# stacks go to OUT/hang-N (stops.sh), and it's killed.
set -eu
rigd=$1 cfg=$2 guitar=$3 out=$4
rm -rf "${out:?}"; mkdir -p "$out/rigd"; dir=$(mktemp -d /tmp/stop.XXXXXX) server= pids= rig=
trap 'kill $pids $rig $server 2>/dev/null || true' EXIT
. /repo/blood/audio/private.sh
RANDOM=${SEED:-1}
# CPUS=0,4: the sound server, rigd and the guitar get only these cores, as if other programs had the rest
on() { :; }; [ -z "${CPUS-}" ] || on() { taskset -a -p -c "$CPUS" "$1" >/dev/null; }
on "$server"
if [ -z "${NO_WP-}" ]; then wireplumber -p main-embedded >"$out/wireplumber" 2>&1 & pids=$!; sleep 1; kill -0 $pids || { tail -3 "$out/wireplumber"; exit 1; }; fi
export HOME=/t/home PIPEWIRE_LATENCY=${FRAMES:-512}/48000 PIPEWIRE_QUANTUM=${FRAMES:-512}/48000
seq=rigd-test-stop
python3 - "$cfg" "$out/rigd/config.json" "$seq" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
c.pop("guitar_ports", None)
c |= {"guitar_port": "guitar:out", "out_ports": ["listener:in_l", "listener:in_r"], "seq_client": sys.argv[3], "record_dir": sys.argv[2].rsplit("/", 2)[0]}
json.dump(c, open(sys.argv[2], "w"))
PY
mkfifo "$dir/go"
/guitar "$guitar" /dev/null 1000 none <"$dir/go" >"$out/guitar" 2>&1 & player=$!; pids="$pids $player"; on $player
exec 3>"$dir/go"
until grep -q ready "$out/guitar"; do sleep 0.05; done
pause() { sleep "$(printf '%d.%03d' $((RANDOM % $1)) $((RANDOM % 1000)))"; }
hangs=0
for n in $(seq "${STOPS:-30}"); do
    LD_PRELOAD=${PRELOAD-} "$rigd" run "$out/rigd/config.json" > >(while IFS= read -r l; do printf '%(%T)T.%s %s\n' -1 "${EPOCHREALTIME#*.}" "$l"; done >"$out/run") 2>&1 & rig=$!; on $rig
    for _ in $(seq 300); do grep -q 'Ctrl+C stops' "$out/run" && break; kill -0 $rig || break; sleep 0.1; done
    around=
    tap() { # NAME CHANNELS FROM...
        local name=$1 ch=$2; shift 2
        pw-record -P "{ node.name = $name node.autoconnect = false }" --latency 1024/48000 --rate 48000 --channels $ch --format f32 --raw - >/dev/null 2>&1 & around="$around $!"
        for _ in $(seq 40); do pw-link -i 2>/dev/null | grep -q "^$name:" && break; sleep 0.05; done
        local ports; mapfile -t ports < <(pw-link -i | grep "^$name:")
        local i=0; for p in "$@"; do pw-link "$p" "${ports[$i]}" </dev/null >/dev/null 2>&1 || true; i=$((i + 1)); done
    }
    tap tap-guitar 1 guitar:out
    tap tap-rig 2 rigd-bus:out_l rigd-bus:out_r
    python3 -c '
import socket, sys
s = [socket.socket(socket.AF_UNIX) for _ in range(2)]
for x, ask in zip(s, (b"judge 1.0\n", b"tuner\n")): x.connect(sys.argv[1]); x.sendall(ask)
while s[0].recv(4096): s[1].setblocking(False)
' "$out/rigd/ears.sock" 2>/dev/null & around="$around $!"
    port=$(aconnect -l | sed -n "s/^client \([0-9]*\): '$seq'.*/\1:0/p")
    send() { aseqsend -p "$port" "$1" 2>/dev/null || true; }
    for _ in $(seq $((RANDOM % 4))); do send "C$((RANDOM % 3)) 0$((RANDOM % 7))"; send "BB 6E 7F"; send "B0 1D $((RANDOM % 2))F"; pause 1; done
    pause 2
    # GuitarMood ends its own first, but nothing waits for them
    when=$((RANDOM % 4)); early=; [ $when = 0 ] || { early="taps first,"; kill $around 2>/dev/null || true; [ $when = 1 ] || sleep "0.0$((RANDOM % 90 + 10))"; }
    # DEAD=1: the sound's clock stops at that moment, so no audio thread gets another turn (the guitar never comes)
    [ -z "${DEAD-}" ] || kill -STOP $player
    from=$(date +%s%N); kill -TERM $rig; how=
    for _ in $(seq $((${LIMIT:-4} * 100))); do kill -0 $rig 2>/dev/null || break; sleep 0.01; done
    if kill -0 $rig 2>/dev/null; then
        how="HANGS," hangs=$((hangs + 1)); cp "$out/run" "$out/hang-$n"
        # the box may not look into it: whoever started the box may (stops.sh), and takes this file away when it has
        echo $n >"$out/hung"; for _ in $(seq 150); do [ -e "$out/hung" ] || break; sleep 0.1; done
        kill -KILL $rig 2>/dev/null || true
    fi
    code=0; wait $rig 2>/dev/null || code=$?; took=$((($(date +%s%N) - from) / 1000000)); rig=
    kill -CONT $player; kill $around 2>/dev/null || true
    echo "$n: $took ms, exit $code, $how $early $(tail -1 "$out/run" | cut -c1-90)"
done
exec 3>&-
echo "$hangs of ${STOPS:-30} hang"
