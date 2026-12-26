#!/bin/bash
# listen.blood on the lines of a real aseqdump, from a port of its own: aseqsend sends to that port's client number alone, so
# neither the pedal nor the rig can get anything. No SysEx.
#
#     cd blood && rigapp/side/private-pair.sh BLOOD
set -u
blood=${1:-blood}
at=$(mktemp -d)
aseqdump >"$at/lines" 2>"$at/err" &
dump=$!
trap 'kill $dump 2>/dev/null; rm -r "$at"' EXIT
client=
for _ in $(seq 50); do
    # the client that belongs to this process, and to no other
    client=$(aconnect -l | sed -n "s/^client \([0-9]*\): 'aseqdump' \[type=user,pid=$dump\]\$/\1/p")
    [ -n "$client" ] && break
    sleep 0.1
done
[ -n "$client" ] || { echo "no private port"; exit 1; }
send() { aseqsend -p "$client:0" "$@"; }
send CF 0B; send BF 6D 03; send B0 07 40; send C0 05; send B0 1B 7F
sleep 0.5
kill -INT $dump; wait $dump 2>/dev/null
want='pc 15 11
cc 15 109 3
cc 0 7 64
pc 0 5
cc 0 27 127'
got=$("$blood" run rigapp.golden_loops.main -- live <"$at/lines")
if [ "$got" = "$want" ]; then echo "private pair: 5 of 5 messages"; else echo "MISMATCH: $got"; cat "$at/lines"; exit 1; fi
