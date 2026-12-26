#!/bin/sh
# Films, keeps, throws away, renders and publishes to a file, all made up: run.sh GUARD-FILM-PROGRAM FOLDER (from clips.py).
# Prints each verb's exit code and answer. Nothing reaches a camera, the rig or the network.
F=$1; cd "$2" || exit 2
export HOME="$2/home"
r() { echo "== $*" | cut -c1-110; timeout 120 nice -n 19 "$F" "home:$HOME" "$@" >out.txt 2>err.txt; echo "exit $?"; tail -1 out.txt | cut -c1-"${W:-300}"; head -c 300 err.txt; }
S="$HOME/Music/fcb-rig/shorts"; T="$S/takes/paper-lanterns-solo"
rm -rf "$S/takes" "$S/film" "$S/backing-queue" "$HOME/.local/share/Trash" "$HOME/would-have-sent.json"
r preflight lanterns-solo
W=1500 r session lanterns-solo
grep -o '"message":"[^"]*"' out.txt
ls "$T"; readlink "$T/keeper"
A=$(ls -d "$T"/2* | sed -n 1p); B=$(ls -d "$T"/2* | sed -n 2p); C=$(ls -d "$T"/2* | sed -n 3p)
grep -h -A3 dropped "$A/take.json" "$B/take.json" "$C/take.json" | tr -d '\n'; echo
r keep "$A"; readlink "$T/keeper"
r list lanterns-solo
r delete "$A"; cp out.txt gone.txt; ls "$T"; readlink "$T/keeper"; ls "$HOME/.local/share/Trash/files" "$HOME/.local/share/Trash/info"
r restore "$(python3 -c 'import json;print(json.dumps(json.load(open("gone.txt"))["gone"]))')"; ls "$T"; readlink "$T/keeper"
r mix "$A"
r play "$A/preview.wav"; cat clips/played
r framing "$C" fretboard picking wide
r queue "$C"
r job "$C"
r renders "$S"
r job "$C"
W=900 r view "$C"
W=900 r check "$C"
r account
W=900 r publish "$C"
head -c 1500 "$HOME/would-have-sent.json"
