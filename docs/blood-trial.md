# Four evenings with Blood

Each evening moves one more part of the rig to Blood. Play as you always do. Each step turns on with one command and off with one, and it stays as you
left it, also after a restart of the laptop (step 1 alone ends with a restart). Only stand-ins have played with these parts so far, never your guitar.

**Before each one:** close GuitarMood, open a terminal, and go to the folder that GuitarMood runs from:
`cd "$(sed -n 's/^Exec=.*--project \(.*\)\/guitarmood guitarmood.*/\1/p; s/^Exec=.* repo=\([^ ]*\).*/\1/p' ~/.local/share/applications/guitarmood.desktop)"`.
Nothing may be left playing: `pgrep -a rigd` prints nothing. **If the sound is ever wrong, too loud or gone:** pull EXP B back, close GuitarMood, and run the
step's *back* line. Take one step an evening, and the next one only after a good one.

## 1. The shifter, the tuner and the note finder

Look first: this builds them from what that folder holds now, and ends with `ok: built`. Nothing else builds them again, so run it also when an older one is there, and after every update.
```sh
(cd blood && ~/.local/opt/blood-0.0.23/blood build dsp --release --emit cdylib -o ~/.local/lib/libdsp.so)
```
On, then open GuitarMood:
```sh
systemctl --user set-environment RIGD_DSP_LIB=$HOME/.local/lib/libdsp.so
```
- **It's on when**, with GuitarMood open, `journalctl --user _PID=$(pgrep -x rigd) | grep shifter` says "from Blood". "In Rust", or nothing at all, means that today's part plays.
- **Play:** SW10 and tune all seven strings, the low B too. Turn the tuning down a half step and play chords and fast single notes. Then a loop in Practice.
- **Wrong would be:** a needle that jumps or sticks, attacks that smear or come late with the tuning down, notes you played counted as missed. If the sound
  stops for some 6 seconds and comes back, the part hung and today's has taken over.

Back:
```sh
systemctl --user unset-environment RIGD_DSP_LIB
```

## 2. The pedal's router

Look first: the pedal is plugged in, and every switch and both treadles work today. On (it builds first, and changes nothing if that fails):
```sh
uv run qtractor_rig.py router blood
```
- **It's on when** `pgrep -a fcb-router` prints a line while GuitarMood is open.
- **Play:** every switch in two banks, bank up and down, SW6 to SW9 on and off in the middle of a riff, the tuner. Rock EXP A and EXP B slowly, then fast. Go from song to song in Gig.
- **Wrong would be:** a press that does nothing or comes late, the board showing another sound than you hear, an effect left on after a song change, a volume
  that jumps or steps. "The Blood router stopped three times: today's plays" on the board means just that.

Back:
```sh
uv run qtractor_rig.py router python
```

## 3. The host: the program your whole sound goes through

Look first: turn the interface down. From here on step 1 no longer matters, because the host has those parts in it. On:
```sh
uv run qtractor_rig.py host blood
```
- **It's on when** `pgrep -a rigd` names `target/blood/rigd` while GuitarMood is open. If the new one died, the board says "The Blood host died: today's plays", and what to do.
- **Play:** the sounds you know best, clean and heavy, each a minute, then SW7, SW8 and SW9 on them. Palm mutes on the low B. Change sounds fast. Then a half
  hour without stopping, and one Take, and listen to it.
- **Wrong would be:** any click or crackle, a sound that's duller, thinner or louder than you know it, a hole between two sounds, a delay under your fingers.
  The doctor counts the dropouts: compare it with an evening on today's.

Back:
```sh
uv run qtractor_rig.py host rigd
```

## 4. The app

Look first: this builds it. It takes a minute, and says `ok: built` four times.
```sh
blood/build-app ~/.local/bin/guitarmood
```
On, then open GuitarMood from the launcher as always:
```sh
~/.local/bin/guitarmood install
```
- **It's on when** `pgrep -a guitarmood` names `.local/bin/guitarmood window`. It has its own router, so step 2 no longer matters. The host stays as step 3 left it.
- **Play:** a whole evening as you'd have it: a few sounds and knobs, a song in Gig, a Section in Practice from slow to full speed, one Take with the cameras,
  "Done for today". Your songs, scores and Takes are the same files, so the other app has them too.
- **Wrong would be:** a button that does nothing, a score you don't believe, a song or Take that's missing, a camera out of step with the sound, a rig that
  plays on after you close the window. "The guitar comes in but nothing comes out" while you hear yourself is wrong too.

Back:
```sh
~/.local/bin/guitarmood install --python
```

Afterwards say which step, what you played and the time on the clock: the logs have the rest. The commands above were run in a made-up home, with
stand-ins for the desktop's services (`blood/golden/app/evenings.py`).
