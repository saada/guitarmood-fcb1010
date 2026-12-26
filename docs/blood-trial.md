# The switch, and the way back

The whole rig is one program now: the app, the pedal's router, the presets and rigd come from `blood/`. Your songs, scores, Takes, guitars and
presets are the same files as before, so both the old programs and these read them. `blood/rehearse-switch` goes there and back on made-up
state and names every file that differs.

**Before each step:** close GuitarMood, and open a terminal in the folder it runs from (`grep Exec ~/.local/share/applications/guitarmood.desktop`
names it). `pgrep -a rigd` prints nothing. **If the sound is ever wrong, too loud or gone:** pull EXP B back, close GuitarMood, and go back.

## The way back, made ready

Do this once, in daylight, before you need it. The Python and the Rust are in git under the tag `old-python`. This puts them in a folder of their
own beside this one and builds the old rigd there; it changes nothing else, and takes about a minute.
```sh
git worktree add ../old-python old-python && (cd ../old-python/rig-host && PATH="$PATH:$HOME/.cargo/bin" cargo build --release)
```

## The switch

It builds the app (a few minutes the first time), then points the launcher at it.
```sh
blood/build-app ~/.local/bin/guitarmood && ~/.local/bin/guitarmood install
```
- **It's on when** `pgrep -a guitarmood` names `.local/bin/guitarmood window` and `pgrep -a rigd` names `blood/out/rigd`.
- **Wrong would be:** a click or crackle, a sound that's duller, thinner or louder than you know it, a press that does nothing or comes late, a song
  or Take that's missing, a rig that plays on after you close the window.

## Back

One line, then open GuitarMood from the launcher as always: the Python, its router and the Rust rigd play again.
```sh
(cd ../old-python && uv run qtractor_rig.py host rigd && uv run qtractor_rig.py router python && uv run --project guitarmood guitarmood install)
```
- **It's back when** `pgrep -a rigd` names `old-python/rig-host/target/release/rigd`.
- The old folder has its own `rigs/`, as they were on the day of the tag. Presets you made or tuned since are only here; to hear them there:
  `cp rigs/*.json rigs/tone.csv ../old-python/rigs/`, and `uv run tone3000.py build` in that folder with GuitarMood closed.

Forward again, from this folder:
```sh
~/.local/bin/guitarmood install
```

When you're sure, the old folder can go. The tag stays, so the first step brings it back.
```sh
git worktree remove ../old-python
```

A fault in the new programs alone doesn't need the old ones: `git log` here, `git checkout` an earlier commit, and the switch's line again.

These commands were run in a made-up home, with stand-ins for the desktop's services (`blood/golden/app/evenings.py`).
