# The arcade pass (D119): what every agent on it shares

**History.** Written when the rig was Python, QML and Rust; the files it names are at commit `137b513`. What's true now: AGENTS.md, README.md, docs/rigd.md.

The owner: "Make the layout feel like a video game. With animations and effects." Before it: "If you can make it feel like
rocksmith then yes", "Make it intuitive. Easy to use. Dumb proof", and the /impeccable polish rules. Our own look and names,
never another game's art, names or sounds.

## The look
- A game's screens, not a tool's: one big thing per screen, a clear primary action, big type, generous focus states. Menus are
  tiles you pick, a song is a stage, the end is a results screen worth reaching.
- Depth from light (FxBackdrop, glow on what is selected or just happened), not from more boxes. Fewer borders and chips.
- Colors are the Omarchy theme's (`Ui.c`), so every theme works, light ones too. The strings keep their hues.
- Text stays: body >= 4.5:1 contrast, never under `Ui.minFont`; what's read mid-song is stage type.
- Icons are `UiIcon`, not emoji or unicode glyphs. No small caps label over every heading, no colored bar down one side of a card.
- Plain words. No invented currencies, levels or streaks that pressure; numbers shown are real ones the app measured.

## The motion
- Take durations, easings and permission from `Fx`. With `Fx.off`, everything is in its final place at once.
- Motion says something: pressed, chosen, arrived, hit, missed, won. 90-320 ms; only a reward runs longer (`Fx.show`), and any
  press skips it. Never delay input or a screen's controls behind an animation.
- **While a song plays (`Fx.playing`) the audio comes first.** No idle animation, no full-window shader or blur, nothing that
  repaints without a note, a beat or a combo causing it. Never shake, zoom or cover the lanes.
- Animate opacity, scale, x/y and rotation; not width/height/font size/layout. No `layer.enabled` on anything bigger than a card.
- Nothing flashes more than 3 times a second, and no full-screen flash.

## Less, then the show (the owner's deslop-ui skill, ~/.claude/skills/deslop-ui)
The final UI is reviewed against that skill and /impeccable. Its text, layout and "less UI" rules hold here: delete text nobody
needs to act, one term per thing, each fact once per screen, one filled primary button and one dominant element per view, no
nested borders, no `a · b · c` strings, no eyebrow labels, badges only for exceptions, no emoji, no layout shift, sentence case
for new text. Where it meets the owner's own "make it feel like a video game, with animations and effects", the owner wins:
glow, light and motion are allowed when they mean something (pressed, chosen, hit, won), never as decoration at rest. The app's
font stays the theme's.

## Files: one owner each
| agent | owns (qml/ unless said) |
|---|---|
| kit | Fx*, UiIcon, Ui*, Main, ModeBar, FootStrip, SearchPanel, HelpLayer, SettingsPage, SetupView, GetStartedPanel, Doctor*, FcbSetupPanel, RemoteCard, README-UI.md |
| lanes | HighwayView, ResultsCard, Learn*, PlanCard, Progress*, SessionRecap, NotesPanel, ShortsPanel (LEARN's page), StemMixer |
| arcade | Gig*, MiniGame* |
| stage | Pedalboard, ToneView, VibePanel, Tuner*, Guitar*, HistoryPanel |
| film | FilmItPanel, TakesPanel, CamerasPanel, StudioView, PipelinePanel, DropsPanel, ShortPreview |

The Fx* files' properties and functions as committed are the contract: the kit agent fills them in, the others use them now.
Need something from a file you don't own? Say so in your report instead of editing it. Small Python bridge changes for your own
screens are fine; keep objectNames and texts that tests use, or update those tests with the change.

## Checks, on a laptop the owner also plays through
- Before anything heavy: `pgrep -ax 'rigd|qtractor' | grep -v ' render '`. If it prints a line the owner may be playing: wait.
- Your own tests only (`uv run pytest -q -n 0 tests/test_X.py`); the lead runs the whole suite at the end.
- The layout audit of your own panels, one agent at a time:
  `flock /tmp/gm-audit.lock nice uv run python tools/layout_audit.py PANEL... --out DIR --jobs 2`. 0 hard, 0 soft at all ten sizes.
- Look at your screens: Read the PNGs in DIR/renders, before and after, small sizes too.
- A frame's cost: offscreen render time per frame of your busiest screen, before and after. Say the numbers.
