# What Gig says the song's place is against what comes out of mpv, on an audio server of its own. A minute. Prints a line for each part.
set -e
cd "$(dirname "$0")"
top=$(mktemp -d); export D=$top
gcc -O2 ear.c -o "$top/ear" $(pkg-config --cflags --libs jack)
here=$PWD; dir=$top/pw; mkdir "$dir"
. ../../blood/audio/private.sh
trap 'kill $server; rm -r "$top"' EXIT
PIPEWIRE_QUANTUM=512/48000 python3 "$here/sync.py"
