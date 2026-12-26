# Bugs in the old code, found while porting to Blood

The port matches the old behavior unless an entry says otherwise.

## `fcb_router.py`

- **`fcb_router.py table` crashes** with `IndexError: tuple index out of range`. `table()` prints every event as a PC or a CC, but
  since D121 the layout also holds `("fx", "lead")` markers. Only that command is affected. The Blood `table` prints them as `fx lead`.
- **The router dies when the rig goes away under a message.** `drain_output()` raises `ALSAError: No such file or directory` when the
  rig's port vanishes between the message and its delivery. GuitarMood starts a new router 2 s later, so the pedal is dead until
  then. The Blood router drops that one burst and joins the new rig at its next check, within 1 s.
- **Two paths into the rig at shutdown.** `_close()` links the pedal straight to the rig before the router's own client is gone, so a
  message in that moment can arrive twice. The Blood router takes its own link out first.

## `remote.py`, the phone page

- A POST that is refused (403 or 404) or longer than 4,096 bytes keeps its connection open with the body unread. The server then
  reads that body as the next request. It still needs the token, so nothing gets in.
- Every connection gets its own thread, with no limit and no timeout. 100 unfinished requests from anyone on the network held
  100 threads.
- `HEAD /api/events` opens the stream, though a HEAD has no body. The Blood server does the same.
- A Take whose file is gone ends the connection with no answer. The Blood server does the same.
