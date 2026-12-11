#!/bin/sh
# D71: SHORTS and NOTES offscreen, no rig, on a copy of the Shorts folder with the owner's kept passes as
# notes files (render_fixture.py): weak spots ready (11 usable passes) and not yet (2), at 900x600 and
# 1920x1080. Writes only under $OUT (default /tmp/d71-render) and the PNGs beside it.
#   sh experiments/d71/shots.sh [OUT]
OUT=${1:-/tmp/d71-render}
HERE=$(cd "$(dirname "$0")" && pwd)
python3 "$HERE/render_fixture.py" "$OUT/shorts" || exit 1
python3 "$HERE/render_fixture.py" "$OUT/few/shorts" 2 || exit 1
cd "$HERE/../../guitarmood" || exit 1
shot() {  # panel size png section
  GUITARMOOD_HISTORY=$OUT/history GUITARMOOD_ONBOARDING=$OUT/onboarding.json GUITARMOOD_DROPS=$OUT/drops.jsonl \
  GUITARMOOD_RESCORE=0 GUITARMOOD_SILENCE=0 GUITARMOOD_REMOTE_HOST=127.0.0.1 GUITARMOOD_REMOTE_PORT=0 GUITARMOOD_REMOTE_CACHE=$OUT/remote \
  GUITARMOOD_FCB_SETUP=$OUT/fcb-setup.json SHORTS_SECTION=$4 GUITARMOOD_PANEL=$1 GUITARMOOD_NO_RIG=1 \
  GUITARMOOD_MIDI_SOURCE="head -2 tests/fixtures/fcb-live.log" QT_QPA_PLATFORM=offscreen GUITARMOOD_SNAPSHOT=$3,$2 \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 chrt -i 0 nice -n 19 timeout 120 uv run --quiet guitarmood 2>&1 | grep -iv warning | tail -3
}
for size in 900x600 1920x1080; do
  shot shorts $size "$OUT/shorts-$size.png" "$OUT/shorts/section.json"
  shot notes $size "$OUT/notes-$size.png" "$OUT/shorts/section.json"
  shot shorts $size "$OUT/shorts-not-ready-$size.png" "$OUT/few/shorts/section.json"
done
ls "$OUT"/*.png
