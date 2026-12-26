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

## `rig-host`, the Rust rigd

- **It can crash while it stops** (SIGSEGV, seen in tests on a busy laptop, D135). The jack crate (0.14) deactivates a client and
  then sets its port and client callbacks to null. PipeWire's libjack tells clients about ports that come and go on a second
  thread, which checks the callback, lets go of its lock and then calls it: null by then. rigd's own clients leaving one after the
  other make such news. The sound has stopped and a take's files are closed by then. What stays behind is `state.json`, `ears.sock`
  and a crash notice. Not fixed in Rust. A fix, not tried: call `jack_deactivate` directly and `std::mem::forget` the clients.
  **The Blood rigd avoids it:** it never registers those callbacks, so there's nothing to call (`blood/audio/jack.blood`).
