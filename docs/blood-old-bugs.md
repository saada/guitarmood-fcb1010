# Bugs in the old code, found while porting to Blood

The port copies the old behavior unless a line here says otherwise. The old code is left as it is.

- `pipeline.title_from` (PIPELINE's card titles) raises `IndexError` when a Section's name is only a word whose lowercase is
  longer than itself, like "İzmir": it cuts the name at an index counted in the lowercase copy.
- `youtube.fill`: when `upload.json` holds its tags as a list and YouTube's limits refuse the edits, the SHORT preview shows
  the list as Python prints it (`['one'`, `'two']`), because it splits `str(list)` at the commas. The port matches it.
- `youtube.publish` raises on a `youtube.json` that isn't JSON. The port refuses instead, names the file, and says a Short may
  be up already, so a broken file never leads to a second upload.
- `render._master` means to refuse a silent mix ("the mix is silent"), but ffmpeg's ebur128 reports silence as -70 LUFS, never
  -inf, so it masters the silence with a gain of 224 dB instead. The port matches it.
