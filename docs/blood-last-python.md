# After the switch: what isn't Blood, and where the old programs are

The Python, the QML and the Rust rigd are out of the tree. Git has them under the tag `old-python`, the last commit with all of it.

**The tag isn't made yet.** It names main's last commit before this branch is merged, not a commit of this branch: `ac90b89` here has already moved
two files that the Python needs. Today that is `6ae02ba`, once it's on main. Right before the merge:
```
git fetch origin && git tag -a old-python origin/main -m "The last commit with the Python, the QML and the Rust rigd" && git push origin old-python
```
To run something from it: `git worktree add ../old-python old-python`. The owner's way back is docs/blood-trial.md.

## What isn't Blood

| What | Where | Why |
|---|---|---|
| Demucs (a song's six stems) | `blood/listen/separate.blood` starts it with `uv` | A PyTorch model; nothing in Blood runs it |
| Basic Pitch (a stem's notes) | `blood/listen/transcribe.blood` starts it with `uv` | An ONNX model with its own pre- and post-processing |
| The checks that drive the real window, a private audio server, or stand-ins | `blood/golden`, `blood/*/side`, `blood/rigd/check`, `blood/screens/highway` | They're outside the program on purpose, and only checks: nothing the owner runs asks for them. `alsa-midi` and `numpy` are what they need |
| `experiments/` | the notebook's scripts | History. Those that import `tone3000`, `qtractor_rig` and the like need the tag |
| A few lines of C | `blood/rigd/check`, `blood/host/plugin/golden` | Made-up plugins and guitarists for the checks |

`guitarmood rigsim` needs none: rigd loads TONE3000 itself (`rigd play`). It gave rigsim.py's numbers on all 39 presets, three times each.

## What the tree can't check any more

- **The golden files' makers** compared today's Python with their files. The files stay as the answers; the makers are under the tag.
- **Side-by-side comparisons** with the Python or the Rust: the rig's commands, effects, pedal MIDI, install, tones, guitars, phone, covers and
  publishing in `golden/app`, the router, the phone server, the whole effects table (`golden/effects/full.sh`) and the plugin hosts. In their place: the kept answers, `golden/effects/kept.json`
  (three renders, bit for bit), and `window.py`, which presses the same things in the real window.
- **`rigd/check/box.sh`, `endure.sh` and `golden/app/take.sh late|taps`** play three real amps from a folder that the tag's
  `blood/host/plugin/golden/tone3000/rig.py` makes. They run here on such a folder.

- **The board, once it's edited.** The old answers for the board hold only for `pedal/tables.blood` as it was at the switch. After an edit the pedal's
  golden check says so and leaves the board out; `blood/check-board` checks the new one.

## Checked without the old code

On this branch, with the Python, the QML and the Rust gone: build-app, check-all, window.py, the other window checks, rehearse-switch, bootstrap and evenings.py (every
command of docs/blood-trial.md in a made-up home, the way back through the old commit included). One check stays wrong, and was so before: with the rig closed,
Studio's "Save and practice" opens an empty practice stage instead of the Section it saved (`golden/songwork/see.py … jobs`, app/learn.blood).
Not run: `rigd/check/box.sh`, `endure.sh` and `take.sh late|taps`, for the folder above.

## The board is compiled in

The router and the app read the board from the program, not from a file. After an edit to `blood/pedal/tables.blood`: `blood/build-app`, then open GuitarMood again.
Its own Install does both (`blood/update`).

## The owner decides

Qtractor stays as the fallback host (`guitarmood rig host qtractor`) until they have played on this one for a while.
