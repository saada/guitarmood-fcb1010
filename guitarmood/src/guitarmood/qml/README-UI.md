# GuitarMood's responsive primitives (D93)

The owner tiles GuitarMood in Hyprland, so the window lives at odd sizes: a third of a screen, half
of 1080p side by side (960x1080) or stacked (1920x540), a full 1080p or 1440p, a 4K screen at scale 2.
Before D93 every file sized itself in `n * u`, one factor from the window. Text fell to 5-9 px on most
tiles, and buttons slid out of modals. These primitives replace that: tokens that follow the window,
and components that adapt to the room they're given. `experiments/README.md` D93 has the numbers.

Everything here is in this folder, so every QML file sees it with no import: `Ui` is a singleton
(`qmldir`), and the `Ui*.qml` components are ordinary types.

## Ui: the tokens

`Main.qml` binds `Ui.width` and `Ui.height` to the window's logical size, so everything follows a retile live.

| token | what |
|---|---|
| `Ui.size` | `"xs"` (w < 760 or h < 460), `"s"` (w < 1100 or h < 620), `"m"` (w < 1600 or h < 960), `"l"` (w < 2400 or h < 1300), `"xl"` |
| `Ui.level` | the same as 0..4: `Ui.level >= 2` means "m or bigger" |
| `Ui.narrow`, `Ui.short` | w < 760 (no two columns), h < 560 (no stacked rows) |
| `Ui.portrait`, `Ui.wide` | h > 1.05 w (960x1080), w >= 1.45 h (room for a side column) |
| `Ui.scale` | 1 at 1440x900, floor 0.9 (small tiles reflow instead of shrinking), cap 1.6 |
| `Ui.px(n)`, `Ui.dp(n)` | a font size / a length given at 1440x900; `px` never goes under `Ui.minFont` |
| `Ui.caption` `label` `body` `bodyLarge` `title` `headline` `display` | font sizes: 12 13 14 16 20 30 46 at scale 1 (caption and label never under 11) |
| `Ui.hero`, `Ui.stage` | stage type (D99), read from 2 m mid-song: `hero` for one value per view (the speed, the score; 128 px at 1280x800, 200 at 1440p), `stage` for the rest of the glance (switch jobs, clean x/3, the loop; 60 px at 1280x800). They follow the window's height (and width), not `Ui.scale` |
| `Ui.fitPx(ink100, room, max, min)` | the biggest size up to `max` at which a text `ink100` px wide at 100 px fits `room`; `UiStageText` uses it |
| `Ui.tracking` | letterSpacing for CAPS labels |
| `Ui.gapXs` `gapS` `gapM` `gapL` `gapXl`, `Ui.margin` | spacing 4 8 12 18 24 at scale 1; a page's edge by size |
| `Ui.radiusS` `radiusM` `radiusL`, `Ui.line` | corner radii and a border's width |
| `Ui.minTouch`, `Ui.touch`, `Ui.touchLarge` | 28 (the audit's floor), a button's height, a big button |
| `Ui.onHue(color)`, `Ui.calm(text)` | the text colour that reads on a solid fill of `color`; an older ALL-CAPS label as a sentence ("OPEN THE DOCTOR" → "Open the doctor") |
| `Ui.c`, `Ui.font`, `Ui.tone(name)` | the Omarchy palette and font (theme.py; follows a theme switch live); a tone name (`good` `warn` `bad` `info` `magic` `accent` or any palette key, or a fixed `"#rrggbb"`) to a colour |
| `Ui.u` | the old `u`, unchanged: an unmigrated panel still gets it from Main.qml |

## Components

Every file starts with a comment that shows how to use it. In short:

**UiText**: a Text in the type scale. It elides by default, so give it a width.
```qml
UiText { role: "title"; text: "History" }
UiText { role: "caption"; tone: "warn"; text: "2 drops"; Layout.fillWidth: true }
UiText { role: "body"; wrapMode: Text.WordWrap; Layout.fillWidth: true; text: help }
```

**UiStageText** (D99): a value read from 2 m. It's set at `max` (`Ui.hero` or `Ui.stage`) and shrinks to
fit its width, down to `min`, where it elides. `fitHeight: true` also keeps it inside a given height (anchors,
or a Layout's `fillHeight` with a `preferredHeight`), and `lines: 2` lets a long name break at a space when
that reads bigger. Its size comes from its width, so in a Layout give it `Layout.fillWidth` and a
`Layout.preferredWidth`. It carries `audit: ["font-large"]`: hero values over 160 px are meant.
```qml
UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; max: Ui.hero; text: speed + " %" }
UiStageText { anchors { left: …; right: …; top: …; bottom: … } fitHeight: true; lines: 2; text: "Who's Crying Now" }
```

**UiButton**: the button. Its height comes from the size (`s` = 28, `m` = `Ui.touch`, `l`), it has an
optional `icon` (a `UiIcon` name) and a dim key `hint`, and it can be `primary` (filled: the one main button of a
view) or `checked` (lit); any other is quiet, with no border. It answers at once (D119): it lights under the pointer, sinks while
held and springs back; Tab reaches it (a ring), Enter and Space press it. A squeezed label elides instead of
escaping. `action: true` marks a modal's action, and the audit checks that every action is on screen. Older callers'
glyphs ("▶", "◂", "✕") are drawn as the icon they mean.
```qml
UiButton { text: "Undo"; hint: "Ctrl+Z"; primary: true; tone: "accent"; action: true; onClicked: … }
UiButton { icon: "search"; hint: "/"; Accessible.name: "Find" }
```

**UiChip**: a pill for a fact, a tag or a status. It isn't clickable unless `clickable: true`. Then its hit
area is at least 28 px tall, but the pill itself stays slim, and the keyboard reaches it. It has no border unless it's lit (`checked`); `icon` puts a UiIcon before the text.
```qml
UiChip { text: "Eb · pitch shifted"; tone: "warn"; filled: true }
UiChip { icon: "warn"; text: "Audio 82 %"; tone: "warn"; clickable: true; onClicked: win.dropsOpen = true }
```

**UiModal**: a sheet over the board. The header (title, subtitle, Close · Esc) and the action footer
always stay on screen, and the body scrolls between them. It's a centred card up to `maxWidth` and
becomes the whole window on xs, narrow or short windows. `fitContent` hugs a short body, and
`scrollBody: false` gives the body the whole space for a `UiList`. `tools` puts a wrapping row under
the title. `actions` are footer buttons, right-aligned; the first is rightmost, so put the main one first.
`footerText`/`footerTone` add a status line. The Escape `Shortcut` stays in Main.qml.
Since D96: `dismissOnScrim: true` closes it on a click outside the card (a palette, a quick sheet),
`cardClicked()` fires on a click on the card's own background (NOTES drops its selected note),
`alignTop: true` pins the card near the top so it grows downward (SEARCH, as results arrive), and
`fitContent` with `scrollBody: false` hugs a list body: give the `UiList` `Layout.preferredHeight:`
its content's height and the card stops there, or at the window, where the list scrolls.
`footerRole: "body"` sets the status line in body type, for a question that must be read (an
"upload anyway?"). `footerInline: true` puts that line beside the actions when they take under 60 % of
the width, so a short footer is one row; it stacks above them otherwise. A sheet that opens over
another (SHORTS → TODAY'S PLAN) is a sibling UiModal under a plain Item root, since a UiModal's
children go into its body (ShortsPanel.qml, TakesPanel.qml).
Since D119 a sheet rises as the board dims (at once with `Fx.off`) and takes the keyboard's focus, `accent` is the light at its top,
and a page is transparent: the shell's stage light shows behind it.
```qml
UiModal {
    anchors.fill: parent
    visible: win.historyOpen
    title: "History"
    onClose: win.historyOpen = false
    actions: [ UiButton { text: "Undo"; action: true; onClicked: … } ]
    UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "…" }   // the body is a ColumnLayout
}
```

**UiScroll**: a vertical scroll area that you fill like a ColumnLayout (`Layout.fillWidth` children).
The ScrollMark bar has its own lane, so content never reflows when the bar appears. `fill: true`
gives the body exactly the area's height and never scrolls.

**UiList**: a ListView with the ScrollMark in its own lane. Use it for long lists. Delegates use
`width: ListView.view.width`.

**UiGrid**: a GridLayout that reflows. It fits as many columns as cells of `minCell` (at scale 1),
up to `maxColumns`, but never more than it has items. Columns are equal, and so are row heights by
default. Give it a width from outside (`Layout.fillWidth`). Its children use `Layout.fillWidth` (and
`fillHeight` for equal-height cards).

**UiRow**: a row that becomes a column below `stackBelow` px of its own width (default: `Ui.narrow`).

**UiFitRow**: a row that shows its children in order while whole ones fit and hides the rest
(`hidden` counts them). It sets its children's `visible`, so don't bind `visible` on them; filter the model.

**UiKeyHints**: a footer line of keys, `[{k: "1–0", t: "switches"}, …]`, most important first.
It shows as many whole hints as fit.

The components that already existed still work: `ScrollMark` (the thin bar) and `Scroller` (the old
scroll area; prefer `UiScroll`).

## The game feel: Fx (D119; the look's rules are docs/arcade.md)

`Fx` is a singleton beside `Ui`: how long things take, how they ease, and whether they move at all. Take every duration, easing
and permission from it. `Main.qml` binds its two inputs:

| | |
|---|---|
| `Fx.off` | no motion: the owner's reduced motion (the highway's setting), a snapshot, the layout audit (`still`, app.py). Everything is in its final place at once. `GUITARMOOD_FX=1` keeps the motion in an audit or snapshot run, to measure it |
| `Fx.playing` | the owner's hands are busy: a loop, today's plan, a gig, a mini-game's round, a Take. Only what a note, a combo, a beat or a press causes may move |
| `Fx.on`, `Fx.ambient` | not off; not off and not playing (idle life) |
| `Fx.tap` `quick` `swap` `show` `stagger` | 90, 180, 320, 900 and 35 ms: a press answers, a state changes, a screen comes in, a reward, one list item after another (the first 8) |
| `Fx.out`, `Fx.pop` | the easings: arriving, and springing back |

```qml
Behavior on x { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
```

| piece | what |
|---|---|
| `FxPanel` | the one frame for cards, tiles and HUD boxes: no border at rest, `hot` lights it, `selected` glows in its `hue`, `pressed` sinks |
| `FxEnter` | how its parent comes in: slides and fades (`from`: below, above, left, right, pop), `order` steps after the first, each time the parent shows. Its place in the layout is final from the first frame, and it takes clicks from then too. `enabled: false` and `play()` to run it by hand. Not on an item with a `Behavior on opacity` |
| `FxCount` | a number that counts: `value` is the truth, `shown` what's drawn; `play(0)` counts up from there, `skip()` ends it (any press), `duration` |
| `FxBurst` | sparks: `burst(x, y, hue, n)`. One pool, one clock that stops with the last spark; `most` alive at once |
| `FxShake` | `go(strength)`: a knock on its `target` |
| `FxBackdrop` | the light behind a screen: `hue`, `energy`. Main.qml has one behind every page, in the mode's hue (on PLAY the sound's), and takes it down while a song plays: a page needs none of its own |
| `UiIcon` | a drawn icon by `name` (`icons.js`: 24 px grid, one stroke weight), `size`, `color`. `known` is false for a name it hasn't got. Never an emoji or a font glyph |

To add an icon, add its path to `icons.js`: `s` is stroked, `f` is filled.

Nothing in the kit runs at rest: `tests/test_fx.py` lists the running animations and counts the frames of a resting window,
of the kit alone and of the whole app in three modes. A new loop needs `Fx.ambient` and a reason.

Offscreen Qt draws in software by default, without the shadows' glow. `QT_QUICK_BACKEND=rhi QSG_RHI_BACKEND=opengl` renders
offscreen the way the owner's screen does. (The software renderer also lets a `UiIcon` show past a scrolled list's clip; the real one
clips it.)

## Migrating a panel (the recipe; HistoryPanel.qml is the worked example)

1. Make the root a `UiModal` (or, for a full-screen view, an Item laid out with Ui tokens). Drop the
   `c`/`u`/`fontFamily` properties and stop passing them from Main.qml (`Ui.c`, `Ui.font`).
2. Replace every `n * u` with a token: `Ui.px(n)` or a role for fonts, `Ui.dp(n)` or a gap for lengths,
   `UiButton`/`UiChip` for anything clickable. Never hand-size a hit area under `Ui.minTouch`.
3. Lay out with Layouts and the reflowing primitives (`UiGrid`, `UiRow`, `UiFitRow`), not fixed x/y.
   Decide per breakpoint (`Ui.narrow`, `Ui.short`, `Ui.level`) what to stack, hide or shorten. Never let
   text shrink below its role: when it doesn't fit, wrap it, elide it or show less.
4. Long text gets `Layout.fillWidth` plus elide, or wrap with `maximumLineCount`. Lists go in `UiList`,
   pages in `UiScroll`.
5. Add the panel to `MIGRATED` in `guitarmood/src/guitarmood/audit/run.py` (list any child component
   that isn't migrated yet, so its findings don't count). Then run
   `uv run --project guitarmood pytest guitarmood/tests/test_layout_audit.py`.
6. Check by eye: `uv run --project guitarmood guitarmood/tools/layout_audit.py PANEL` writes
   `/tmp/guitarmood-audit/contact/PANEL.png` with every size on one sheet. Read it.

## The layout audit

```
uv run --project guitarmood guitarmood/tools/layout_audit.py              # every panel, the full matrix (~10 min)
uv run --project guitarmood guitarmood/tools/layout_audit.py history --quick
uv run --project guitarmood guitarmood/tools/layout_audit.py --relint     # re-judge the last renders (rules changed)
```
It renders offscreen with no rig (`GUITARMOOD_NO_RIG=1`, idle priority) on `audit/fixtures.py`'s
data. It writes `findings.csv`, `summary.csv`, `scores.csv` and `contact/<panel>.png`. The rules are
in `audit/lint.py`'s docstring. An item can opt out with `property var audit: "exempt"`, or with a
list of rule names; use that sparingly and say why in a comment. One case recurs: a list row's own
buttons (TAKES' KEEP and DELETE) read as actions to the audit, but they act on their row and are reached
by scrolling to it, so they take `audit: ["action-hidden"]` (and every row must fit the list's height).

## The foot strip and LEARN's stage (Main.qml, D99)

`FootStrip` sits along the bottom of the board in every layout: the FCB's ten switches in its own 2x5 order
(SW6-10 on top), each with its job and its light, then UP / DOWN and EXP A / B when there's room beside the
switches. Its data is `rig.state.foot` (state.py `foot()`): rig.py's layout in a preset bank, the router's
practice tables (practice.py `SWITCHES` in bank 9 LEARN, `FILM_SWITCHES` in bank 8 FILM, D100), so a layout change
shows by itself; a job's words are state.py `JOB_WORDS`. It gets `footH`
(about a quarter of the board) and gives way to two touch-high rows on a tight window. Since D105 it is full height in
the pedal's modes (PLAY, LEARN's stage, FILM's pre-flight on a window over 560 px tall) and slim (three
quarters) on a page for the hands. LEARN's stage is `LearnStage` (`rig.shorts.stage`, state.py `learn_view()`).
While the note highway is up (`win.highwayWide`) it is `compact` at `footCompactH` (about half): one row, SW1-5
(what the feet press in LEARN) and EXP B, each switch's number and light in a narrow column at the cell's left so
its job takes the cell's height; the top row (SW6-10's effects) is a line of names in the head, a lit one with its LED.
A press, from the pedal or the screen (`pulse`), makes its cell sink and spring back with a ring of light (D119), also
while a song plays: the foot caused it. A job's transport glyph (state.py's "■ STOP") is drawn as an icon.

## The shell: four modes, pages and sheets (Main.qml, D105; GIG makes five, D110)

The window is one structure: `ModeBar` (the modes as the game's menu with a lit plate that slides to the one picked,
the status light, Find, the guitar, Setup), an optional banner line, the page slot, the foot strip. `win.mode` is the mode on screen and
`win.page` the page over it (`win.trail` is the stack; `win.back()` and Esc pop it). The pedal drives the
mode: `rig.state.mode` (state.py, from the router's LEARN and FILM banks, `rig.state.modeBanks`) changing
brings its mode up at its root. A click on a tab changes the screen only, never the sound. The page slot slides in from the side
the new place is on (`pageSlot.arrive()`), except into a song: that cuts straight in. The bar says only what's unusual: the
status light has words when the rig isn't live or the doctor has a cause, a tab has a pedal while the feet are there and the
screen isn't, a dot while something goes on in it, and the gear has a dot until Setup is done.

- Each mode's root: PLAY the board; LEARN `LearnHome` (today's plan, next up, practice, Sections, songs,
  progress) or `LearnStage` while practicing or with the pedal in LEARN's bank; FILM the FILM IT pre-flight
  then TAKES; TONE `ToneView` when it's there, else the pedalboard over VIBE.
- Pages fill the slot: a panel with `page: true` (UiModal's page mode, Close reads Back). `win.homeOf`
  says which mode a page belongs to (options, studio, notes, progress, pipeline are LEARN's; takes is
  FILM's; vibe is TONE's when ToneView is there; setup, drops, fcb, cameras sit over any mode).
  `win.open(name)` reaches any place by name; `GUITARMOOD_PANEL=name` does the same at launch.
- Sheets sit over the page (`win.guitarsOpen`, `searchOpen`, `pitchOpen`, `historyOpen`, `setlistOpen`,
  `planOpen`, `phoneOpen`, `recapOpen`) and Esc closes the top one first.
- The doctor (D103) is its own sheet over everything: `HelpLayer` (the stage banner and DOCTOR), opened by
  the mode bar's status light (`DoctorLight` inside it), D, the banner, or `win.open("doctor")`. While it's
  up, Main.qml's Esc stands down and HelpLayer's closes it. SETUP is a page whose body is `SetupView`
  (D103's checklist); `?`/F1, `open("getstarted")` and a first launch land on it.

Mounting another view: app.py's `views()` says which optional files exist (`ToneView.qml`,
`SessionRecap.qml`, `HighwayView.qml`) and Main.qml loads the optional ones with a `Loader` and an `ignoreUnknownSignals`
`Connections`. The contract, per view: an Item that fills what it's given, reads its own context
properties, and talks back by signals. ToneView: `page` (set true), `close()`, `askClaude()` (VIBE opens as
a page over it); `tone.show()` from anywhere brings the TONE mode up. SessionRecap (D104) stays one full-window
line, last in Main.qml (`id: sessionRecap`): it shows itself by `session.state.phase`, `win.open("done")` calls
its `done()`, and Main's Esc stands down while it's up (its own Esc cancels the countdown).

**The highway slot** (LEARN, wave 4): `highwayLoader` (objectName `highwaySlot`) in LEARN's stage column.
With `HighwayView.qml` in qml/ it takes the stage while a loop plays (`win.practicing`: the router's
practice on, or today's plan running) and LearnStage is the stage otherwise. While it's up (`win.highwayWide`)
it has the stage's whole width and height under the mode bar: NOTES' pane beside the stage steps aside (TAB, N
and the view's own TAB open NOTES' page) and the LEARN HOME row folds into the view's controls (`homeButton`:
◂ HOME, Esc); the foot strip goes `compact` (one row, about half the height). Gems are sized by lane height, so the height is what reads from 2 m
(D106 follow-up). Signals it may send: `openPanel(name)` (any `win.open` name, e.g. "options", "notes";
"tab" opens NOTES) and `close()` (back to LEARN's home). A view with a results card shows it inside itself.

A new view adds its file to `views()` and one Loader here; the layout lint treats the last visible `page`
panel as the panel for its action and close rules, so a page needs a reachable Back unless it is a mode's
root (`closable: false`).

## The pedalboard's slot (Main.qml)

`Pedalboard` fills a slot: the hero card's full width, `board.pedalboardH` tall (25% of the board's
height, 24% when short, clamped to 120 to 210 logical px at scale 1). It gets `anchors.fill` and draws in
its own unit `s = slot height / 140` (D92: 120 px keeps s at its readable 0.85; 210 px is s = 1.5).
A chain longer than the slot scrolls sideways inside it; the foot strip below shows every switch's state
anyway (D99). On the tiny layout there's no slot.

Its text never goes under `Ui.minFont` (D96: `board.fpx(n)` is `max(11, n * s)`). Under about s = 1.5
the gear makes room rather than the text shrinking: a knob's column widens to its pedal's longest label
(and to `Ui.minTouch`), the pedal with it, a stompbox's LED, name and brand stack under its knobs, and
the brand line gives way when it would reach the footswitch. So on a short slot the chain is longer and
scrolls sideways sooner; every label still reads.

## DOCTOR and SETUP: views to mount (D103)

Self-contained views with a documented root API, so the stage bar (ModeBar, agent F) mounts them by
name as a full-height page or a sheet. Each reads its own context property, and none needs Main.qml state.

**The `doctor` context property** (`doctor_bridge.Doctor`, the status light's model):

| member | what |
|---|---|
| `level` | `"ok"`, `"warn"` or `"stop"` (stop = something stops the sound) |
| `headline`, `fix` | the one cause and its fix in plain words ("EXP B is at the heel: rock it forward") |
| `cause` | its id (doctor.CAUSES: `rig_error`, `interface`, `guitar_link`, `tuner`, `volume`, `crackles`, …), "" when fine |
| `action`, `actionLabel` | the fix a button can do (`restart`, `relink`, `open_input`, `tuner_off`, `reconnect_pedal`, `reset_quantum`, `raise_buffer`, `reload_preset`) and its words; "" when only the owner can |
| `banner` | true while a stop-level cause is on and not hidden |
| `findings`, `checks`, `chain` | every cause found (top first), "what I checked" rows `{name, level, words}`, the signal chain `{stage, level, words}` |
| `busy`, `said`, `since`, `open` | a fix running, its result, seconds the cause has been on, whether the sheet is open |
| `runFix(id)`, `recheck()`, `setOpen(bool)`, `hideBanner()` | slots |

**DoctorView.qml** (an Item: page or sheet body): `signal openPanel(string name)` (`"drops"` = the full
log), `property bool showDrops`, `property int recent`. It scrolls by itself (a UiScroll inside).
```qml
DoctorView { anchors.fill: parent; onOpenPanel: name => win[name + "Open"] = true }
```
**DoctorSheet.qml**: the view in a UiModal (`signal openPanel`, `close()`). **DoctorBanner.qml**: the stage
banner, `signal openDoctor()`; anchor it across the top. **DoctorLight.qml**: the status light for the
mode bar (a tick, a warning triangle or a stop square, plus the headline when there's a cause; `showHeadline`, `openOnClick`,
`framed`, `signal clicked()`).
**HelpLayer.qml** is what Main.qml mounts today, in one line: the banner and the sheet over every page
(z 60, above the start/stop overlay, so a failed start shows RESTART THE RIG). A shell that mounts
DoctorView as a page can keep HelpLayer for the banner, or mount DoctorBanner itself.

**The `getStarted` context property** (SETUP, `onboarding_bridge.GetStarted`): `steps` (rows with `id`,
`group`, `groupTitle`, `title`, `why`, `how`, `done`, `skipped`, `detail`, `action`, `label`, `required`,
`next`), `groups`, `done`, `total`, `skipped`, `complete`, `firstRun`, `chip`, `dismissed`; slots
`refresh()`, `setOpen(bool)` (marks SETUP seen), `setSkipped(id, bool)`, `setDismissed(bool)`.

**SetupView.qml** (an Item: page or sheet body): `signal open(string action)` (the step's panel: `fcb`,
`guitars`, `studio`, `shorts`, `cameras`, `takes`, `phone`, `vibe`; `doctor` opens the doctor first),
`property int current` (-1 = the next step), `reset()`. Two panes (checklist beside the step) from
860 px wide, one pane with ALL STEPS below that. **GetStartedPanel.qml** is it as the SETUP sheet
(`? `/F1, the footer chip, and the first launch: app.py opens it when `getStarted.firstRun`).
```qml
SetupView { anchors.fill: parent; onOpen: action => win.openFromGuide(action) }
```

## TONE: the tone words (ToneView.qml, tone_bridge.py, D102)

`ToneView` is the vocab.csv words for the playing preset as big buttons, with A/B, undo and reset to
shipped. A word moves the same tone.csv cells as `tone3000.py tune` (`tune_cells`) and is heard in a
fraction of a second (the live preset rebuilt, its own Program Change). Every word is a HISTORY entry
(kind `tone`, with its cells), so Ctrl+Z and HISTORY take it back.

Mount it as a page (agent F's TONE mode), in place of the sheet line in Main.qml:

```qml
ToneView { anchors.fill: parent; page: true; visible: mode === "tone"
           onAskClaude: win.openVibe("tune", "") }
```

- `page: true` draws it as a page (its own background, no Close, no Esc). `page: false` (the default) is a
  UiModal sheet that emits `close()` on Close or Esc.
- `close()`: the sheet wants to close. Main.qml's line calls `tone.hide()`.
- `askClaude()`: the Ask Claude button. Open VIBE's tune panel (and close the sheet).
- It follows the playing preset only while it's visible (`onVisibleChanged: tone.setShown(visible)`), and
  leaving it puts B back if A was playing.

The context property `tone` (app.py `make_tone`, a `ToneBridge`):

- `tone.state`: `{stem, name, pc, live, why, shown, words: [{word, why, does, ok, reason, diff}], busy, error,
  last: {word, diff, how, ms, notes, say, heardS}, ab: {ok, on: "a"|"b"}, shipped, changes, canUndo}`.
  A word is `ok: false` when it would change nothing on this sound, and `reason` says why.
- `tone.shown` (bool), `tone.show()`, `tone.hide()`, `tone.setShown(bool)`.
- `tone.say(word)`, `tone.ab("a"|"b")`, `tone.toggleAB()`, `tone.reset()`, `tone.undoLast()`.
- Words only write while GuitarMood's own rig runs (`live`). With `GUITARMOOD_NO_RIG=1` it shows the words
  and changes nothing. The VIBE tune panel has a "Faster: say it in words" button that opens it.
- The phone's TONE tab (remote.py) is the same object: `tone.brief()`.
- Audit panel: `tone` (the TONE mode's page, D105: Main.qml mounts it with `page: true`; `tone.show()` brings the mode up).

`StemMixer` (LEARN's practice card) is the stem mixer's faders, from `rig.shorts.coach.mix`
(practice.py `mix_brief`), and it sends `rig.shortsAction("mix", "drums=40" | "reset")`.

## DONE FOR TODAY and the session recap (SessionRecap.qml, D104)

`SessionRecap` is one full-window `UiModal` bound to the `session` context property (session_bridge.py
`Session`); Main.qml mounts it once, last: `SessionRecap { anchors.fill: parent }`. A shell that moves it
keeps that one line. It shows itself whenever `session.state.phase` isn't `"idle"`:

| phase | what it shows |
|---|---|
| `arming` | the pedal's gesture (the tuner, SW10, tapped 3 times within 2 s): a 5 s countdown; any press, KEEP PLAYING or Esc cancels; STOP NOW skips it |
| `stopping` | "Closing the rig…" (Engine.stop off the UI thread) |
| `finishing` | the queue (Backings, renders and their QC) running now the rig is off: one bar for all, one per job, and today's practice below |
| `recap` | minutes, clean passes, speed gains, takes kept, Sections, the camera gap, the load guard, each Short ready with OPEN and UPLOAD (PRIVATE) (UPLOAD ANYWAY when QC asks first), tomorrow's plan |
| `starting` | PLAY AGAIN or any switch on the pedal: the rig is coming back (the first press is replayed once it's live) |

Root API:
- `done()`: DONE FOR TODAY from anywhere in the shell, the same as `session.done("button")`. PlanCard
  (plan over), FILM IT (keeper kept) and SHORT (render waiting) carry their own button for it.
- `phase` (read only): the phase above.
- `signal openShort(string dir)`: a Short's OPEN; by default `takes.openShort(dir)`.
- `signal closeApp()`: CLOSE GUITARMOOD; by default the window closes (the rig is already off).

`session.state`: `{phase, countdown, jobs: [{id, kind, name, state, progress, note, error}], active,
progress, recap, since, finished_s, message, how}`; slots `done(how)`, `stopNow()`, `cancel()`,
`playAgain()`, `refreshRecap()`. `recap` is session.py `recap()`. The audit's `done-finishing` and
`done-recap` panels render both with a simulated queue (`GUITARMOOD_SESSION_JOBS`).

## LEARN's note highway (D106): a view to mount

**HighwayView.qml** (an Item: a page, or over LEARN's stage) is the Section's notes coming toward a line,
read from 2 m: a lane per string of the song's own tuning (the tab's `tuning`, 6 or 7 strings; B standard
only when the tab names none), highest on top as NOTES draws its tab, in NOTES' string colours, a gem per
note with its fret in big type and its technique (h, p, b, /, ~, pm…) as a badge, a sustain's tail, a chord's notes in one
bracket, a quick repeat of the same fret smaller and outlined with its number (a dot only where a number can't fit), what to play
now ringed, what's played faded, shaded bars (numbered under the lanes) and a line on every beat,
the hand's positions as boxes above the lanes ("7–10", coming in ahead of the line), and in the
heads-up row the hand now → next, the last note in words ("LATE 24 ms ▸", "PLAYED 7 · WANTED 5",
"MISSED 5 ON A"), the streak and the live accuracy with a meter. After each pass **ResultsCard.qml**
sits over the lanes until the next pass's notes come (or ✕): accuracy, right/judged, best streak,
early/late tendency, against this Section's best at this speed and level, the bars that cost the most
(a tap drills one), and one NEXT button (faster, level up/down, drill bars X–Y, slower, again). Its one bare %
is the accuracy (right ÷ judged): the trainer's speed says so ("PASS 1 · AT 85 % SPEED"), the best and its
difference are accuracy points ("VS YOUR BEST OF 80", "+5"), and coach's after-pass score, if it's ever shown
there, reads "AFTER-PASS SCORE n".

Root API:

| member | what |
|---|---|
| `feed` | the live bridge (default: the `live` context property, agent J's; tests pass FakeLive) |
| `model` | the highway bridge (default: the `highway` context property, `highway_bridge.Highway`) |
| `speed` | the record's speed 0..1 (default: the Section's, from the model) |
| `reducedMotion` | colours and words only, no pulses, rings, sparks or slides (default: `highway.reducedMotion`) |
| `showResults` | the card after each pass (default true) |
| `barsWanted` | the zoom: bars from the line to the right edge (default: the model's `bars`, kept in highway.json; 0 = two bars, one where the notes are too tight). − / +, the wheel, a pinch (D116) |
| tools row | SPEED − / + (keys `,` `.`; `model.nudgeSpeed`), SHOW n BARS (`-` `=`), METRONOME (`M`; the `metronome` context property, metronome_bridge.py): the same in LEARN and GIG |
| `backdrop` | a fill under it all, when it's mounted over another view |
| `homeButton` | a ◂ HOME button in its controls, sending `close()` (LEARN's stage sets it: its own row steps aside) |
| `game`, `gameBar` | GIG (D110): the run's score state for the heads-up row, and a Component that stands in for the chips line (the song, level, speed, progress, PAUSE/RESTART/QUIT), so a game's page above the lanes is LEARN's height |
| `signal openPanel(string name)` | `"tab"` (NOTES) |
| `signal close()` | back to where it was mounted from (LEARN's home) |
| `judge(e)`, `heardOne(h)` | what its Connections on `feed` call (tests may call them) |

```qml
HighwayView { anchors.fill: parent; onOpenPanel: name => win.push(name === "tab" ? "notes" : name) }
```

**The `highway` context property** (`highway_bridge.Highway`): `view` (the gems and the grid, built once
per Section or level: `notes` [{id, t, d, s, f, req, ch, rep, room}], `chords`, `hands`, `barLines`,
`beats`, `barStarts`, `loop`, `level`, `maxLevel`, `required`, `ghosts`, `strings`, `names`, `openMidi`,
`tuning`, `source`, `guessed` (an AUTO tab: the view says "AUTO TAB · GUESSED"), `status`), `results` (the last
pass's card: `highway.pass_result` plus `pass_no`, `partial`, `ghosts`), `level`, `wait`,
`reducedMotion`, `pinned`; slots `refresh()`, `setLevel(int)`, `setWait(bool)`, `setReducedMotion(bool)`,
`nextStep(kind, arg)`, `dismissResults()`, `finishPass()`. Whoever registers `live` calls
`highway.set_live(live)` (app.py passes it in if `live` is already a context property). A pass ends on
`live.passEnded(s)` (its stats are the card's numbers; without that signal, when every note asked for is
judged or the loop wraps), a wrong note says what `played_midi` was, and the highway follows the judge's own
level (`live.level` on `live.changed`) unless the owner chose one for this Section. FakeLive replays J's
recordings too (`fake_live.from_jsonl`, `tests/qml_highway.py snap ... --log live-pass.jsonl`). Levels come from
`live_levels.notes_for(tab, level)` and `MAX_LEVEL` (agent J) when that module is there; without it every
note is asked for and the level controls hide.

Where `live` hears the guitar doesn't change any of this (D112): on rigd it listens on rigd's ears (the
detector in Rust, inside the audio host, ~20 ms sooner), on Qtractor or an older rigd through its own capture
and worker. The signals, fields and the verdicts themselves are the same; `latencyMs` is just smaller.
The tuner (`tuner.Tuner`, the API mini-games can use) reads through rigd's ears the same way.

Nothing runs per frame in Python, and no binding per note: `live.songTime` moves one strip, interpolated
between the feed's updates by a FrameAnimation (at most 0.25 s past the newest update, so a stopped or
waiting player holds still), and the strip holds only the gems near the line (a ListModel slid twice a
second of song time). Main.qml's `highwaySlot` (D105) loads it in LEARN's stage while a loop plays, or
while `highway.pinned` (the audit fixtures `highway` and `highway-results`: app.py `GUITARMOOD_HIGHWAY=1`
with `GUITARMOOD_PANEL=learn-stage`, `GUITARMOOD_FAKE_LIVE=auto|LOG`,
`GUITARMOOD_FAKE_LIVE_AT=seconds|finish`, `GUITARMOOD_FAKE_LEVELS=1`). `tests/qml_highway.py` shows it
alone (`snap`, `events`, `bench`).

## GIG (D110): a whole song for fun, the score at the end

**GigView.qml** is the fifth mode's root (`views().gig`, Main.qml's `gigLoader`, Ctrl+5, the mode bar's GIG tab in
orange). It reads the `gig` context property (`gig_bridge.Gig`; the rules are `gig.py`) by `gig.state.phase`:

- `list`: the songs with stems as cards filling the page: a stage-size title, the artist, length (hidden when unknown)
  and tuning, REAL TAB / AUTO · GUESSED / NO TAB YET, the chosen level's stars and best big, and L1-L5's stars and bests
  under them at the speed chosen. The chosen card has a thick orange border and ▶ SW1. Above them: the chosen song,
  LEVEL 1-5, SPEED 100-50 % and ▶ PLAY IT. Under them: the mini-games row.
- `loading`, `countin`, `playing`, `paused`: `HighwayView` over the whole song (`model: gig.model`, GIG's own
  highway bridge; `feed: gig.feed`, the live judge), with `game: gig.state.run` (SCORE, × with "×3 IN 7", the
  streak and the last note in its heads-up row; the hand and the accuracy step aside), `controls: false` (the
  level and speed are fixed in a run) and `showResults: false`. The count-in and PAUSED sit over the lanes.
- `done`: **GigEnd.qml**, the end screen: the score (hero type), the stars, NEW RECORD (or FIRST RECORD) with the
  record before, accuracy, best streak, hit/early/late/wrong/missed, the hardest stretch with PRACTICE IT IN LEARN
  (`gig.practise()`: Main.qml's `gig.practiseIn(id)` opens LEARN's stage on that Section), ▶ AGAIN, NEXT SONG, SONGS.

The `gig` property: `songs` (the cards, their own signal: a judged note never rebuilds them), `state` {phase, shown, songCount, song, card, level, levelName, speed, speeds, source, guessed,
record, status, run {score, scoreText, mult, streak, nextMult, toNext, total, count, countOf, beat}, result, lines,
jobs, busy}, `model`, `feed`; slots `refresh()`, `setShown(bool)`, `select(id)`, `nextSong()`,
`prevSong()`, `setLevel(int)`, `setSpeed(int)`, `cycleSpeed()`, `start()`, `pause()`, `resume()`, `togglePause()`,
`restart()`, `quit()`, `back()`, `practise()`, `job(name)` (a foot strip cell's `gig:<job>` key).
Main.qml calls `gig.setShown(win.mode === "gig")`: while GIG is on screen or a song plays it has the pedal's LEARN
bank (state.py's mode "gig", `rig.state.modeBanks.gig`), and a pedal step to a preset bank during a song changes
the sound, not the page. In GIG the foot strip is its one compact row (`shell.footCompact`, as under LEARN's highway
and in a mini-game round): SW1-5 are GIG's jobs, and the lanes or the songs get the height.

**The mini-games row** (D111's games): under the songs, one compact `MiniGameCard` per game from
`games.state.games` (objectName `minigames`, titled MINI-GAMES; hidden when `views.minigames` is off). A card emits
GigView's `minigamePicked(id)`; Main.qml answers `games.pick(id)` and `win.open("games")`, so every game starts from
the one mini-games page (LEARN's), which then has LEARN's SW1-5 as D111 says.

Audit fixtures: `gig` (the songs), `gig-run` (a run 70 s in on a SIMULATED judge), `gig-end` (the end screen with a
NEW RECORD): app.py `GUITARMOOD_GIG_DEMO=list|countin|run:S|end|live` with `GUITARMOOD_GIG_SONG`
(`tests/fixtures/fake_live.attach_gig_from_env`), records in `GUITARMOOD_GIG`.

## NOTES: a real tab, the song's tuning, and the notes model (D107)

NOTES draws the Section as a Guitar Pro-style tab: the record's real tab when the owner has dropped one
(a .gp3/.gp4/.gp5/.gpx/.gp or MusicXML file, on NOTES or on STUDIO with the song selected, or
`uv run notes.py import SONG_ID FILE [--track N]`), else the AUTO guess from the guitar stem, labelled
as a guess with a confidence per bar. `tabs.py` reads, keeps (`stems/<song>/tab.json`, the file as
`tab-source.<ext>`) and lays the tab on the record bar by bar; `notes.section_notes` serves it.

**The notes model** (`notes.section_notes(section, mode=None)`, and `notesView.state.section` in QML)
is what the live judge and the note highway read. Fields older than D107 keep their meaning.

| field | what |
|---|---|
| `source` | `"file"` (a real tab) or `"auto"` (basic-pitch's guess: trust its onsets, not its frets) |
| `tuning` | the record's: `{strings` (MIDI, string 1 = the high one, first), `name` ("C standard"), `labels` (["c","G","Eb","Bb","F","C"]), `source`: `file`/`owner`/`songs.csv`/`assumed`} |
| `mode` | `"recorded"` (the record's shapes on the owner's matching strings, played with the Section's pitch shift) or `"mine"` (the same pitches fingered on B E A D G B E) |
| `plan` | `tabs.as_recorded`: `{offset, shift` (semitones the rig must shift: C standard is -4), `retune` [(string, from, to)], `unused` [strings]} |
| `notes[]` | `{id, t, d, midi, di, string, fret, tech, techs, bend, edited, added, …}` on the Record's clock |
| `shown`, `first` | the strings the notes are fingered on (MIDI, string 1 = the high one, first): the record's as recorded, B E A D G B E in `mine`; `string` k is `shown[k - first]`. Draw lanes from these, not from `tuning` (the highway does: `highway_bridge.load_current`) |
| `score` | the drawn bars (a real tab's, or the AUTO guess quantised to the beat grid): `{bars, strings, labels, first}` |
| `file`, `track_name`, `align` | the tab's file, its track, and `{offset, scale, error_ms, found, method}` |
| `pitch_st` | the record's distance from the guitar's tuning, as kept with the Section (studio.set_section_sound), or null. It never moves the rig |

- `midi` is always the **record's** pitch. `di` is what the owner's guitar sounds at that string and fret
  before the rig's pitch stage: `midi - plan.shift` in `recorded` mode, `midi` in `mine`. Judge the DI
  against `di`, not `midi - pitch_st`: the owner may play a C-standard tab as recorded with no pitch shift set.
- `string` is the owner's string, 1 (high E) to 7 (low B), in both modes; `fret` is on that string.
- A tied note is one note: its `d` runs to the end of the tie. `tech` is the one-letter legacy technique
  (`h p / \ b ~ pm x NH AH T`); `techs` lists all of them; `bend` is in semitones (a full bend is 2).
- `t` comes from the alignment: each played bar (repeats unrolled) has `t0`/`t1` on the record, and its
  notes sit at their place in the bar. The owner nudges the tab in 10 ms steps.

**The view's model** (`notesView`): slots added by D107 are `importTab(url)`, `chooseTrack(int)`,
`importTrack(url, track)`, `cancelImport()`, `setMode("recorded"|"mine")`, `setPitch(int)`, `nudge(ms)`,
`removeTab()` and `setTuning(name)`. `state.picker` lists a file's tracks while the owner picks one, and
`state.importing` is set while tabs.py runs.

**NotesPanel.qml geometry** (for tests and overlays): `notePoint(id)`, `timePoint(t, string)` and
`headPoint(i)` give scene points, and `barAtTime(t)` gives the drawn bar under a time. `fretPx` is the fret
digit size: `Ui.stage * 0.42 * zoom` (at least 14), shrunk until one whole system fits (never under Ui.minFont). With vertical room to spare, the staff grows up to 1.6×. The digits grow up to 1.25×, but never past 0.9 of the string spacing, so a chord's digits never touch. The bars keep their width. On a page under 760 px (`compact`) the banner fits on one line, the help line is hidden and the last pass shows one line. On LEARN's page that gives 22 px at 1440x900 and 38 px at 2560x1440, up from 13 and 21 (experiments/d107/digits.csv). The view shows whole systems only and scrolls by whole systems. Lanes over the staff that the score never uses take no room.

## Mini-games: a page and a row of cards to mount (D111)

Three short rounds, judged from the guitar's DI by the live judge (`minigames.py` holds the rules and needs no Qt;
`minigames_bridge.py` is the `games` context property). NOTE HUNT (60 s): a note name, find it anywhere, or ON A
STRING, before its timer runs out; a streak shortens the timer. POCKET (75 s): pick on the click as it speeds up,
TIGHT within 25 ms, OK within 60 ms. SHAPE SHIFTER (75 s): a chord's notes one at a time, root first. Bests go to
`~/.config/guitarmood/minigames.json` (`GUITARMOOD_MINIGAMES` moves it; conftest points every test at a tmp one).

**The entry.** `win.open("games")` pushes the page (its home is LEARN). It mounts from `views.minigames`
(app.py `views()`), so a build without it shows nothing. `GUITARMOOD_PANEL=games` opens it at launch.

**A slot of cards elsewhere** (the game mode's song list): one `MiniGameCard` per game, from `games.state.games`.
```qml
RowLayout { Repeater { model: games.state.games
    MiniGameCard { game: modelData; compact: true; Layout.fillWidth: true
                   onPlay: id => { games.pick(id); win.open("games") } } } }
```
`MiniGameCard`: `game` (`{id, name, rule, short, seconds, best, key, current}`), `compact` (a slim row: name, best,
PLAY), `startWords` (the pedal's way to it, "SW1 STARTS IT"), `signal play(string id)`. `current` lights the card (the
pedal's PREV/NEXT move it). It fills the height it's given: the rule fitted to its width, the best as a big number,
the round's length and `startWords` on the last line; the picker makes a card `compact` when its cell is under 170 dp.

**The `games` context property** (`minigames_bridge.Games`):

| member | what |
|---|---|
| `state.phase` | `pick` (all games), `card` (one game: rule, best, START), `count` (3-2-1), `round`, `end` |
| `state.game`, `info`, `games`, `best`, `options` | the game shown, its `{id, name, rule, short, seconds}`, every card, its best, `{string}` (NOTE HUNT ON A STRING) |
| `state.round` | `{left, seconds, score, combo, mult, hits, misses, wrong, last, target, …}`: `target.text` is the stage-size word (a note, a BPM, a chord), `target.sub` its line, `target.notes` SHAPE SHIFTER's pills, `target.limit/left` NOTE HUNT's timer |
| `state.end` | `{score, best, before, newBest, latency_ms, lines[]}` |
| `state.pedal`, `listening`, `error`, `pinned` | SW1-5's jobs and words (bank 9), the ear on, why a round couldn't start, a demo state |
| `pick(id)`, `next()`, `prev()`, `go()`, `stop()`, `back()` → bool, `press(job)`, `setOption("string", bool)`, `setShown(bool)` | slots; `press` takes `game-go`, `game-prev`, `game-next`, `game-stop`, `game-quit` |
| `verdict(e)` | each judgement as it lands: `{kind` (`hit`, `wrong`, `miss`, `note`, `shape`, `tight`, `ok`, `off`), `text`, `points`, `mult`, `latency_ms}` |
| `quit()` | the pedal's QUIT: the page leaves |

**MiniGamesView.qml** (a UiModal, `page: true`): `signal leave()` (QUIT), `back()` (Esc: a round stops, a card
returns to the picker, false on the picker). Keys: Space/Enter start, ←/→ change game. It calls `setShown`, and
while shown the router hands LEARN's SW1-5 to the games (START, PREV GAME, NEXT GAME, STOP, QUIT) live, by
`Engine.set_games(table)`; the foot strip shows them (`RigState.games_jobs`). Hiding the page gives the row back
to Practice. During a countdown or a round (`win.gamesRound`) the foot strip is its one compact row, as under the
note highway (`shell.footCompact`), and the target fills the freed height: ≥ 2× the strip's labels at every size. Nothing polls: a round runs on one single-shot deadline timer and the ear's notes.

**Detection** comes only through the live judge's seams, the ones `live_bridge.Live` uses: the capture's public
`listen`/`unlisten` (Practice's, or a `practice_coach.Capture` of its own) and `live_bridge.spawn_worker()` with
live_judge's frames. A port of the judge that keeps those seams (D112: rigd) drops in under the games.

**Demo states** (tests and the audit): `GUITARMOOD_GAMES_DEMO=SPEC` pins `pick`, `card:G`, `count:G`, `round:G`
or `end:G` (G: `hunt`, `hunt-string`, `pocket`, `shapes`), built by the real rules on scripted notes. A pinned
state ignores the pedal and never writes a score. The audit fixtures are `games`, `games-card-*`,
`games-hunt` (ON A STRING), `games-pocket`, `games-shapes` and `games-end-*`.

## The arcade pass (D119)

`docs/arcade.md` has the rules for look and motion. Added or changed since the sections above:

| file | what |
|---|---|
| `GigArt` `GigButton` `GigSongRow` `GigStars` | GIG's cover (or a poster drawn from the title), its buttons, a song's row, the stars. Keys: left / right choose, Enter plays |
| `MiniGameArt`, `MiniGameCard` | a game's picture; the whole tile is the button (`quiet`: a row beside GIG's songs; `startWords` is gone) |
| `LearnQuest`, `words.js` | today's plan as a line of stops; a step's name in plain words |
| `HighwayView` tools row | speed, bars shown, metronome; the metronome's sound and level are under More |
| `Pedalboard` | draws the model's list in its order, unknown blocks too; a lit cable runs through what is on |
| `ToneView` | `shape` (the faders), `vocab`, and each word's `to`: where it would push them |
| `TunerView` | one note, one instruction; the needle is the reading itself, never eased |

FILM's two pages have no title while their tabs are on screen: the lit tab says it.
