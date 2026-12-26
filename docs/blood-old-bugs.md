# Bugs the port found in the old code

The Blood port matches these on purpose, so old and new can be compared. Fix them in both, or once the Python is gone.

| Where | What happens | What's right |
|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 |
