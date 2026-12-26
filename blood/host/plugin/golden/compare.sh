#!/bin/sh
# Runs the same script on rigd's hosts and on these, and compares every sample bit, message and value: compare.sh SCRATCH_DIR
# Offline: no audio device, no MIDI port. The LV2 plugins are installed ones.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
blood=${BLOOD:-$HOME/.local/opt/blood-0.0.23/blood}
mkdir -p "$1" && s=$(cd "$1" && pwd)
cc -shared -fPIC -O2 -Wall -o "$s/echo.clap" "$here/echo.c" -lpthread
mkdir -p "$s/lv2/work.lv2" && cp "$here"/work.lv2/*.ttl "$s/lv2/work.lv2/"
cc -shared -fPIC -O2 -Wall -o "$s/lv2/work.lv2/work.so" "$here/work.c"
export LV2_PATH="$s/lv2:/usr/lib/lv2"
bad=0
check() {
    sh "$here/../../golden/gen/make.sh" "$s" "$2" "$3" > "$s/rust-$1.txt" 2> "$s/rust-$1.err"
    (cd "$here/../../.." && nice -n 19 "$blood" run host.plugin.main -- "$2" "$3") > "$s/blood-$1.txt" 2> "$s/blood-$1.err" || true
    n=$(diff "$s/rust-$1.txt" "$s/blood-$1.txt" | grep -c '^[<>]' || true)
    [ "$n" = 0 ] || bad=1
    if [ "$2" = clap ] && ! diff "$s/rust-$1.err" "$s/blood-$1.err"; then bad=1; fi
    echo "$1: $(wc -l < "$s/rust-$1.txt") lines, $n different"
}
check clap clap "$s/echo.clap"
off='{"port":"activate","kind":"cc","channel":0,"cc":21}'
check stereo lv2 '{"uri":"http://gareus.org/oss/lv2/dpl#stereo","label":"Limiter","activated":true,"params":{"3":6.0,"4":-3.0},"bindings":[{"port":3,"kind":"cc","channel":0,"cc":20,"hook":true},'"$off"',{"port":4,"kind":"pitchbend","channel":0,"cc":0,"log":true,"invert":true,"hook":true}]}'
check mono lv2 '{"uri":"http://gareus.org/oss/lv2/darc#mono","label":"Mono","activated":false,"params":{"2":20},"bindings":['"$off"']}'
check eq lv2 '{"uri":"http://gareus.org/oss/lv2/fil4#stereo","label":"Match","activated":true,"params":{},"bindings":[]}'
# the made-up plugin: worker, default state, re-activation, and a knob that waits for soft takeover (65/127 of its range)
check work lv2 '{"uri":"urn:rigd:test:work","label":"Work","activated":true,"params":{},"bindings":['"$off"']}'
check takeover lv2 '{"uri":"urn:rigd:test:work","label":"Work","activated":true,"params":{"2":2.0472441},"bindings":[{"port":2,"kind":"cc","channel":0,"cc":20}]}'
check octaver lv2 '{"uri":"http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_","label":"Octaver","activated":true,"params":{"2":-12,"6":70},"bindings":['"$off"']}'
exit $bad
