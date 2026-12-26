# Screens in Blood's `ui` 0.0.23

**State: nothing draws yet.** `blood check` accepts a screen, but no program or test that uses the fetched `ui` links on this
machine, so there is no PNG, no frame time and no kit. "Ran" below means run here; "read" means from ui's README or source.

## What stops the build (ran)
Blood holds fetched packages to stricter rules than our own code, and `ui`'s Linux host breaks two of them:
1. With `BLOOD_CC` set to the wgpu wrapper from ui's README: `refused external package ui ... webgpu/webgpu.h is outside package root`.
2. With the stock clang 23.1.5, for a build and for a `ui.FakeShell` test: `GNU-style inline assembly is disabled`
   (`UI_LINUX_DEP_LIB` in `linux/ui_linux.h`, used by `shell_linux.c`).

`blood guide packages` and `blood guide ffi` show no setting for either. Both guards protect against fetched code, so getting round
them is the owner's decision. The likely way is to build `ui` from a source checkout as our own workspace member, as its README does.
That means trusting its C code as if it were ours. It's untested.

## Our QML pieces in `ui` (read)
| QML | Blood `ui` |
|---|---|
| Repeater, ListView | a `for` loop with `row_ix`/`col_ix`; `v.list` with `ui.VList` for long lists |
| Behavior, NumberAnimation | `Style.animate`, `Style.transition`, `v.spring`; springs, not easing curves |
| Shortcut | `v.key(key, mods, msg)`; Ctrl arrives as `cmd` |
| Image, UiIcon | `v.image` (pixels uploaded by us), `v.icon` |
| TextInput | `v.field`, `v.text_field` |
| Rectangles and text at a position | `v.paint_rect`, `v.paint_text`: a group's rectangles, then its text, then its children |
| UiButton, UiChip, UiModal | `ui.kit` has buttons, badges and dialogs; matching today's look means writing ours |
| UiFitRow, UiStageText | ours to write, with `v.measure_text` |
| Reduced motion | `w.prefer(.Reduced)` |
| FileDialog | none on Linux: `ui.desktop` returns `Unsupported` |
| Accessible | no screen reader support on Linux |
| PinchHandler | nothing found for Linux |

Also missing on Linux: an input method under Wayland, and horizontal scrolling.

## Glow and shaders (read)
- `Style.gradient` (two colors, linear) and `Style.shadow_blur` (a soft shadow) are there.
- `v.tris` takes a color per corner, so a fan of triangles makes a round glow. Triangle edges aren't antialiased.
- The Linux shader can draw a round glow (`QUAD_GLOW`, `ui.engine.glow_quad`), but no `View` call sends one.
- `PaintRect.material` picks a custom shader, but the Linux renderer has no code for it.
- No blur of what's behind on Linux: `frost` is macOS only.

## NOTES as data (runs)
`learning.drawn.sheet(...)` gives everything NOTES draws, compared number for number with `notes_bridge.section_view`. The
window draws the `Sheet` and works nothing out itself. How each number maps to the paper stands in the module's own doc.

| Draw | From |
|---|---|
| Bars, beats, beams, rests, tuplets, P.M. runs | `sheet.bars` (`tabs.DrawnBar`), `bar.w` cells wide, x from 0 to 1 inside the notes |
| String names and the tuning | `sheet.labels`, `sheet.first` (the owner's number for the top line), `sheet.tuning` |
| Colors over a note | `sheet.mark_of(note, beat)`: one mark per pass, newest first, plus missed, edited and added |
| Weak bars | `sheet.weak`, matched on `bar.cb` |
| The strip under the tab | `sheet.pass` |
| "Not a real tab" and guessed bars | `sheet.source`, `sheet.guessed_grid` |

Clicks go back as `learning.notes_screen.Msg`: a bar's number is `TapBar(bar.cb)`, a note's new fret `SetNote { id: note.id, … }`.
The playhead is `notes_screen.State.position`, in the song's seconds, between `bar.t0` and `bar.t1`; `beat.t` places it.
