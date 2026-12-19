#!/bin/bash
# D98: one offscreen GuitarMood under probe.py (no rig, nothing of the owner's touched).
#   run.sh TAG idle|press [CHECKOUT]     CHECKOUT: a `git archive` of another commit (the baseline), default this one
# idle: 20 s idle after start (GM_IDLE_S); press: 30 Program Changes written into its MIDI source FIFO
# (GM_PRESSES, GM_GAP ms apart), then idle. GM_TRACE=1 records event/flush/frame times (analyze.py),
# GM_TIMERS=1 counts the timer events per receiver. GM_NICE: the app's nice (19 default; the press runs used 0).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
THIS=$(cd "$HERE/../.." && pwd)
TAG=$1; MODE=$2; REPO=${3:-$THIS}
OUT=${GM_OUT:-/tmp/gmperf/out}; mkdir -p $OUT /tmp/gmperf/root/state /tmp/gmperf/root/cache
R=/tmp/gmperf/root
export GUITARMOOD_NO_RIG=1 QT_QPA_PLATFORM=${GM_QPA:-offscreen} GUITARMOOD_NO_COVERS=1 GUITARMOOD_SILENCE=0
export GUITARMOOD_DROPS=$R/state/drops.jsonl GUITARMOOD_HISTORY=$R/state/history GUITARMOOD_ONBOARDING=$R/state/onboarding.json
export GUITARMOOD_FCB_SETUP=$R/state/fcb-setup.json GUITARMOOD_REMOTE_CACHE=$R/cache/remote GUITARMOOD_FILM_THUMBS=$R/cache/thumbs
export GUITARMOOD_VIBE_DIR=$R/cache/vibe GUITARMOOD_SUGGEST_DIR=$R/cache/suggest GUITARMOOD_RESCORE=0 SHORTS_NO_WORKER=1
export GM_IDLE_S=${GM_IDLE_S:-20}
unset GM_FIFO
case $MODE in
  idle) export GUITARMOOD_MIDI_SOURCE="sleep 99991";;
  press) F=/tmp/gmperf/fifo-$TAG; rm -f $F; mkfifo $F; export GM_FIFO=$F GUITARMOOD_MIDI_SOURCE="cat $F";;
  replay) export GUITARMOOD_MIDI_SOURCE="cat $REPO/guitarmood/tests/fixtures/fcb-live.log" GM_IDLE_S=${GM_REPLAY_S:-6};;
esac
cd $REPO/guitarmood
export GM_T0=$(date +%s.%N)
PY=$THIS/guitarmood/.venv/bin/python
PYTHONPATH=$REPO/guitarmood/src nice -n ${GM_NICE:-19} $PY $HERE/probe.py $OUT/$TAG.json > $OUT/$TAG.err 2>&1
pkill -f "^sleep 99991$"
rm -f /tmp/gmperf/fifo-$TAG
python3 -c "
import json,statistics as s;d=json.load(open('$OUT/$TAG.json'))
p=[x for x in d.get('presses',[]) if x is not None]
q=sorted(p)
print('$TAG', {k:d.get(k) for k in ('idle_cpu_pct','idle_wakeups_main_per_s','idle_wakeups_all_per_s','idle_frames_per_s','first_frame')}, ('press median %.1f p90 %.1f max %.1f n=%d'%(s.median(q),q[int(len(q)*0.9)],q[-1],len(q))) if q else '')
"
