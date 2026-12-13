#!/bin/bash
# sustain.sh OUT SECONDS: the rig (qtractor_rig.py up) for SECONDS, with pw-top and clocklog.sh, then down.
OUT=$1; T=$2; mkdir -p $OUT
uv run qtractor_rig.py up > $OUT/rig.log 2>&1
pw-top -b 2>/dev/null | awk '{print systime(), $0; fflush()}' > $OUT/pw &
PW=$!
sleep 10
experiments/d84/clocklog.sh $OUT/clock.csv $T
kill $PW
uv run qtractor_rig.py down >> $OUT/rig.log 2>&1
pgrep -x qtractor > /dev/null && echo "WARN qtractor still running"
exit 0
