# Bugs the port found in the old code

Each is matched on purpose or fixed in both, so old and new can be compared.

| Where | What happens | What's right | Now |
|---|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
