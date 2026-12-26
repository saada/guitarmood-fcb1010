# runner

Carries out what `shell/rig.blood` decides: the rig's programs, the one router, the guard, signals, timers and starting again.
A window talks to it over two channels. The interface is at the top of `runner.blood`. The live GuitarMood doesn't use it yet.

`side/main.blood` is a whole program around it without a window. Such a program needs `allow_ffi: true` on `runner`, and
`ffi: Ffi { symbols: ["execve"] }` for starting again.

## How it can end

| | The rig |
|---|---|
| closed, or SIGTERM, SIGINT, SIGHUP | stops, also in the middle of a start |
| kill -9 or a crash while it starts | the guard stops it |
| kill -9 or a crash while it's live | plays on, and the next start joins it, as today. With `guard_live: true` in `shell.rig.Rig`, the guard stops it |
| a second GuitarMood closes | plays on: it belongs to the first |

The router and every kept program die with this one in all of them.

## The window's own programs

`Keep` is for programs that talk in lines, `KeepAs` for a recorder (`raw`), a camera (SIGINT, so ffmpeg closes its file) or heavy work
(`quiet`, and `Pause` while the rig plays). `Started` means the program itself runs. `Ended` without `Started` means it never did.

This has all that `filming/child.blood`'s `beside` and `end` do, so filming's camera can move here and those two can go. Its `run`
isn't here: it waits for a whole command, pauses it beside a live rig, follows ffmpeg's progress file and gives a finished file its name.

## Checks

`blood test runner`, and the whole life with stand-ins for rigd, TONE3000 and systemd, on ALSA ports of its own and a HOME of its own.
It needs `alsa_midi`, from GuitarMood's venv, and takes about 5 minutes:

```
blood build runner.side.main -o side && blood build shell.guard.main -o guard && blood build router.app.main -o fcb-router
python runner/side/life.py ./side ./guard ./fcb-router [NAME...]
```

Not run yet: the real systemd unit, the real rigd, and Qtractor's save before it closes.
