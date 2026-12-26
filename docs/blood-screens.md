# Screens in Blood's `ui` 0.0.23

`blood/vendor/` is our unpatched copy of the official `ui` packages (its README says why). Three packages build on it:

| Package in `blood/screens/` | Holds | May use `ui` |
|---|---|---|
| `drawing` | every number: sizes, colors, places, curves | no |
| `kit` | the look: text, boxes, light, controls | yes |
| one per screen (`highway`) | State, Msg, `update`, draw functions | through `kit` first |

## Rules
1. **Numbers go in `drawing`, as pure functions.** Port one against today's QML with golden values (`drawing/golden`); for something new,
   test what it promises (`drawing/tests.blood`). Then break it and see the test fail.
2. **Make one `kit.Look.new(w, h)` a frame** and take sizes from `look.ui`, colors from `look.c`. No loose colors in a port.
3. **Text goes through `kit.text`,** with its size from `drawing.fit_px`; nothing shrinks or cuts it for you. Never under `drawing.MIN_FONT`.
4. **Mix see-through colors yourself:** `c.alpha(0.3).on(behind)`. `ui` blends in linear light and Qt in sRGB, so real alpha looks brighter.
   Keep real alpha for light and for things that fade over it.
5. **Mind the order in a group:** rectangles, then texts, then triangles and children. Give light its own `kit.place` under the numbers.
6. **Never color alone:** a verdict, a heat or a state also has a word, a shape or a height.
7. **Honor `still`** (reduced motion): no springs, sparks or rings that move. Colors stay.
8. **Call `kit.fonts(mut sh)` once** after opening the window.

The pieces: `fill`, `framed`, `text`, `glow`, `fade`, `quad`, `slash`, `place`, `button`, `chip`, `panel`, `row`.
`panel` and `button`'s lit state are checked by the compiler but no screen has drawn them yet.

## Build, look, time
From `blood/`, with `BLOOD_CC` set to the `clang-wgpu` wrapper beside wgpu-native (its flags stay on):
```
blood build screens.highway.main --release -o OUT/highway
OUT/highway screens/highway/demo.json shot OUT.png 12.3 forge        # or today; add -still for reduced motion
python3 screens/highway/bench.py OUT/highway screens/highway/demo.json 600 10.5 forge
```
Neither opens a window. The bench draws every frame in full, waits for the GPU, and refuses beside a live rig. Target: p99 under 8 ms.

## The two highways
- `today.blood`: HighwayView.qml as it is (`screens/pictures/today-over-blood.png`, today's on top).
- `forge.blood`: notes are steel that heats on its way to the anvil, a hit strikes sparks, and a combo takes the metal from cold iron to
  white hot. Not in it yet: the chips and the Speed, Show, More and Tab buttons.

## Today's QML in `ui`
| QML | Here |
|---|---|
| Repeater, ListView | a `for` loop; `v.list` with `ui.VList` for long lists |
| Behavior, NumberAnimation | a curve in `drawing`, from the time; or `Style.animate`, `v.spring` |
| Shortcut | `v.key(key, mods, msg)`; Ctrl arrives as `cmd` |
| Image, UiIcon | `v.image`, `v.icon` |
| TextInput | `v.field`, `v.text_field` |
| Slanted lines, strokes | `v.canvas`: smooth edges, which triangles don't have |

## Gaps on Linux (read in ui's source, not tried)
No file dialogs (`ui.desktop` returns `Unsupported`), no screen reader support, no input method under Wayland, no horizontal
scrolling, no pinch, no custom shaders and no blur of what's behind. Glows are triangles with a color per corner.
