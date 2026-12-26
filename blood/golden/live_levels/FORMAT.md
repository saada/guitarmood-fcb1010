# live_levels: golden inputs and answers

`cases.json` is what `live_levels.py` answers today. A port is right when it gives the same answers.
The file is UTF-8 JSON, one case a line. Every tab in it is made up.

Times are seconds and floats are IEEE 754 doubles, written with the fewest digits that read back as the
same double. Compare every answer exactly, floats too: the module only adds, subtracts, multiplies and
divides doubles, so the same operations in the same order give the same bits.

## Top level

| Key | What it is |
|---|---|
| `format` | 1 |
| `module` | `"live_levels"` |
| `levels` | the top level, 5 |
| `cases` | tabs with their answers |
| `guess_grid` | beat grids guessed from attack times alone |
| `next_level` | the adaptive step |

## `cases[]`

Inputs:
- `name`: what the case is about.
- `tab`: the notes, not always in time order. Each has `id` (a string, unique in its tab), `t` (a number,
  sometimes written as an integer) and `midi` (an integer; missing or `null` counts as 0).
- `grid`: `null`, or `beats` and `downbeats`, ascending lists of times. `downbeats` may be missing or
  empty, which counts as none. Fewer than two `beats` counts as no grid.

Answers:
- `rank`: an object from note id to its rank, 1 to 5. Key order means nothing.
- `counts`: five integers, how many notes level 1, 2, ... 5 asks for.
- `asked[]`: for each `level`, the `ids` it asks for, in order: by `t`, then `midi`, then input order.
  Levels below 1 act as 1 and above 5 as 5.

## `guess_grid[]`

`times` (ascending attack times) in; `beats` and `downbeats` out. `gig.py` uses this one directly.

## `next_level[]`

`level` and `history` (accuracy percentages, newest last) in; `next`, the level to play next, out.

## Rules that are easy to lose

- Sort by `t`, then `midi`, keeping input order for ties. A chord is measured from its first note, so notes
  0.02 s apart don't chain into one long chord. A gap of exactly 0.03 s still belongs to the chord.
- The beat length is the element at `beats/2 - 1` (integer division) of the sorted gaps, 0.5 s with two beats.
- A bar's highest note is its first highest attack, and its lowest note its first lowest attack.
- The guessed beat is the element at `n/2` of the sorted gaps longer than 0.03 s, doubled while under 0.3 s.
  `(last - first) / beat` is cut toward zero.
