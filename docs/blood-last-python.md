# After the switch: what isn't Blood, and where the old programs are

The Python, the QML and the Rust rigd are out of the tree. Git has them under the tag `old-python`, the last commit with all of it.

**The tag isn't made yet.** The commit it names is the one right before the removal, `ac90b89` on `blood-switch`:
```
git tag -a old-python ac90b89 -m "The last commit with the Python, the QML and the Rust rigd" && git push origin old-python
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

## The owner decides

Qtractor stays as the fallback host (`guitarmood rig host qtractor`) until they have played on this one for a while.
