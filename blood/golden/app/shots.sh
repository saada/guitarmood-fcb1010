#!/bin/bash
# The window's screens as pictures, from made-up data, with no window: shots.sh [APP] SCRATCH. Without APP it builds one.
# Fails when a picture can't be made, a look changes nothing, or Ctrl+Z on History doesn't put a real file back.
set -eu
cd "$(dirname "$(realpath "$0")")"
# check-all's own `tool` tries again when another program takes the build; alone, it's one try
type -t tool >/dev/null || tool() { local out=$1; shift; "$BLOOD" "$@" >"$out" 2>&1; }
[ $# = 2 ] || { (cd ../.. && tool "$1/build" build app.main -o "$1/app") || { cat "$1/build"; exit 1; }
    (cd ../.. && tool "$1/build" build filming.hands.main -o "$1/app-film") || { cat "$1/build"; exit 1; }
    mkdir "$1/empty"; [ "$("$1/app-film" "home:$1/empty" list 2>&1)" = '{"takes":[],"resting":0}' ] || { echo "app-film: $("$1/app-film" "home:$1/empty" list 2>&1)"; exit 1; }
    set -- "$1/app" "$1"; }
app=$(realpath "$1") dir=$(realpath "$2") here=$PWD
song=$here/../../screens/highway/demo.json
wrong=0 all=0
is() { all=$((all + 1)); if [ "$2" != "$3" ]; then echo "$1: $2, not $3"; wrong=$((wrong + 1)); fi; }
mkdir -p "$dir/history"
# entry AGO KIND TITLE [MORE]
entry() {
    local t=$(($(date +%s) - $1)) id
    id=$(date -d "@$t" +%Y%m%d-%H%M%S)-000000000-0000
    mkdir "$dir/history/$id"
    printf old >"$dir/history/$id/0.bak"
    printf '{"id": "%s", "t": %s.0, "kind": "%s", "title": "%s", "files": [{"path": "%s", "saved": "0.bak"}]%s}\n' "$id" "$t" "$2" "$3" "$dir/file" "${4:-}" >"$dir/history/$id/meta.json"
}
entry 900000 tab "Imported a tab for “Made-up riff”, bass and two guitars"
entry 260000 guitar "New guitar “Paper Telecaster”"
entry 90000 tone "Installed “Glass Clean” on bank 2, switch 4" ', "pr": 12'
entry 8000 knob "Slapback Clean: delay mix -12 dB, reverb decay 1.8 s, high cut 6000 Hz, and the chorus a little slower than it was before" ', "undone_by": "later"'
entry 7000 knob "Undo: Slapback Clean: delay mix" ', "is_undo": true, "undoes": "x"'
entry 240 section "Changed the section “Verse 2”: bars 17 to 24"
printf new >"$dir/file"
for look in plain forge; do
    "$app" shot "$dir/highway-$look.png" look=$look "song=$song" at=10.5 "history=$dir/history" 2>"$dir/said" || { cat "$dir/said"; exit 1; }
    "$app" shot "$dir/history-$look.png" look=$look "song=$song" at=10.5 "history=$dir/history" keys=H 2>"$dir/said" || { cat "$dir/said"; exit 1; }
    "$app" shot "$dir/history-narrow-$look.png" look=$look width=480 height=800 "history=$dir/history" keys=H 2>"$dir/said" || { cat "$dir/said"; exit 1; }
done
for s in highway history history-narrow; do is "$s: the looks differ" "$(cmp -s "$dir/$s-plain.png" "$dir/$s-forge.png" && echo no || echo yes)" yes; done
is "looking at History changes nothing" "$(cat "$dir/file")" new
"$app" shot "$dir/undone.png" "history=$dir/history" "keys=H Ctrl+Z" 2>"$dir/said"
is "Ctrl+Z puts the file back" "$(cat "$dir/file")" old
is "the undo is an entry of its own" "$(ls "$dir/history" | wc -l)" 7
echo "$all checks, $wrong wrong"
[ $wrong = 0 ]
