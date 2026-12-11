#!/bin/sh
# D75: the PIPELINE panel offscreen, no rig, at 900x600 and 1920x1080, over three trees:
#   real   the owner's songs and Sections (read only; covers extracted into a tmp folder)
#   twelve experiments/d75/fixture.py's thirteen songs, one per stage (SIMULATED)
#   empty  no songs
# plus SHORTS (its new PIPELINE button) and GET STARTED (its GOOD TO KNOW) over the real tree.
# Run from the repo root, only with no rig up (pgrep -x qtractor empty). Out: /tmp/d75-shots/*.png
set -e
OUT=/tmp/d75-shots
mkdir -p "$OUT" /tmp/d75-covers /tmp/d75-empty/records /tmp/d75-empty/shorts
[ -d /tmp/d75-twelve ] || python3 experiments/d75/fixture.py /tmp/d75-twelve
cd guitarmood
shot() {  # name size panel [records section]
  env GUITARMOOD_NO_RIG=1 GUITARMOOD_MIDI_SOURCE="head -2 tests/fixtures/fcb-live.log" GUITARMOOD_SILENCE=0 GUITARMOOD_DROPS=/tmp/d75-drops.jsonl QT_QPA_PLATFORM=offscreen \
      GUITARMOOD_NO_COVERS=1 GUITARMOOD_COVERS=/tmp/d75-covers GUITARMOOD_RESCORE=0 GUITARMOOD_SNAPSHOT_MS=3000 \
      GUITARMOOD_HISTORY=/tmp/d75-history GUITARMOOD_ONBOARDING=/tmp/d75-onboarding.json \
      ${4:+SHORTS_RECORDS=$4} ${5:+SHORTS_SECTION=$5} \
      GUITARMOOD_PANEL="$3" GUITARMOOD_SNAPSHOT="$OUT/$1-$2.png,$2" \
      OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run --quiet guitarmood >/dev/null 2>&1
  echo "$OUT/$1-$2.png"
}
for size in 900x600 1920x1080; do
  shot pipeline-real "$size" pipeline
  shot pipeline-twelve "$size" pipeline /tmp/d75-twelve/records /tmp/d75-twelve/shorts/section.json
  shot pipeline-empty "$size" pipeline /tmp/d75-empty/records /tmp/d75-empty/shorts/section.json
  shot shorts-real "$size" shorts
  shot getstarted-real "$size" getstarted
done
