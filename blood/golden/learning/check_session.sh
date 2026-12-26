#!/bin/bash
# check_session.py on an audio server of its own, with no devices (blood/audio/private.sh). Everything goes to a new folder
# in SCRATCH. PYTHON has GuitarMood's libraries and COACH_PYTHON coach.py's.
#   bash check_session.sh BENCH LISTEN PYTHON COACH_PYTHON SCRATCH [spread|controls|edge|late|edges|speeds|drill|mixing|beat|switching|seam|alone]
# `switching` runs the app itself (blood/build-app), named by APP. `seam` too, with RIGD for the metronome and SEAM_S seconds. `alone` with CLICK for it, the Blood rigd.
set -eu
export BENCH=$(realpath "$1") LISTEN=$(realpath "$2") COACH_PYTHON=$4
python=$3 here=$(dirname "$(realpath "$0")") dir=$(mktemp -d "$5/s.XXXX")
. "$here/../../audio/private.sh"
trap 'kill $always $server 2>/dev/null || true' EXIT
trap 'exit 1' TERM INT
# Another ear that's there before any player, so a player links to it by itself as it starts: nothing is lost to a late link.
PIPEWIRE_QUANTUM=512/48000 ffmpeg -nostdin -loglevel error -f jack -channels 1 -i Always -ac 1 -ar 48000 -flush_packets 1 -f f32le "$dir/always.raw" & always=$!
cp "$dir/jack.conf" "$dir/client.conf"
cat >"$dir/guitar.sh" <<'SH'
#!/bin/bash
# The made-up guitar: the song's right channel off the graph, as raw float32 mono 48 kHz.
ffmpeg -loglevel error -f jack -channels 1 -i Guitar -ac 1 -ar 48000 -flush_packets 1 -f f32le - & ears=$!
trap 'kill $ears; exit' TERM
seen=
while kill -0 $ears 2>/dev/null; do  # each new player anew
    if [ "${LINK_LATE:-}" ] && [ -z "$seen" ]; then
        pw-link -o 2>/dev/null | grep -q Practice:out_1 || { sleep 0.01; continue; }
        seen=$EPOCHREALTIME; sleep "$LINK_LATE"
        until pw-link Practice:out_1 Guitar:input_1 >/dev/null 2>&1; do sleep 0.01; done
        echo "$seen $EPOCHREALTIME" >>"$SESSION_DIR/links"
    fi
    pw-link Practice:out_1 Guitar:input_1 >/dev/null 2>&1; sleep 0.05
done
SH
chmod +x "$dir/guitar.sh"
export XDG_CACHE_HOME=$dir/cache SESSION_DIR=$dir SHORTS_CAPTURE=$dir/guitar.sh SHORTS_RECORDS=$dir/records SHORTS_SECTION=$dir/section.json
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$here/../../..:$here/../../../guitarmood/src
steps="old new again compare"; [ "${6:-}" ] && steps=$6
for step in song $steps; do "$python" "$here/check_session.py" $step; done
