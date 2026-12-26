# The phone page's server

The HTTP side of `guitarmood/src/guitarmood/remote.py` in Blood: the token, the page, the state, the event stream, the actions'
way in and a Take's bytes. **Nothing in the app uses it yet.** What an action does, what the state holds, the QR code and the
phone's copies of Takes stay in Python, because they read and press GuitarMood's own objects.

`remote` is the part without sockets: heads, tokens, ranges, bodies. `remote.app` is the program, on one thread:
`phone-server HOST PORT PAGE`. HOST is a numeric address, and port 0 is any free one.

## The lines

| To the server | |
|---|---|
| `token TOKEN` | who may come in; before it, nobody |
| `state JSON` | the newest snapshot; the first one opens the door |
| `answer ID JSON` | an action's answer |
| `media ID file TYPE PATH`, `none`, `error "why"`, `drop` | a Take's file, or why not |
| `stop`, or the end of stdin | ends it and every open stream |

| From the server | |
|---|---|
| `listening PORT` | the first line |
| `ask ID {"action": …, "arg": …}` | an action from the phone, to answer within 3 s |
| `media ID TAKE` | which file is it |
| `stream 1`, `stream -1` | a phone came or went |

The token comes in on stdin: any program on the laptop can read another's arguments.

## Checks

On 127.0.0.1, with made-up data. From `blood/`, with `PYTHONPATH=..:../guitarmood/src`:

```
blood test remote
blood build remote.app.main -o remote/app/phone-server
python remote/side/compare.py       the same bytes to the old server and this one
python remote/side/limits.py        silence, crowds and GuitarMood's end (35 s)
cd ../guitarmood && PYTHONPATH=..:src:../blood/remote/side python -m pytest -p blood_server tests/test_remote.py
```

The last one puts this server under GuitarMood's own tests of the phone page.

## Stricter than the old server

- A refused POST's body is thrown away. The old server reads it as the next request.
- A header line without a name is a 400. The old server drops the lines from there on.
- 64 connections at most, and 30 s to finish a request. The old server starts a thread for each and waits forever.

## Weak spots in both

None lets anyone in without the token.

- The page is plain HTTP and the token is in its address. Whoever can listen in on the network can read it, and it works until OFF.
- `GUITARMOOD_REMOTE_TOKEN` takes any token, also a short one. It's meant for benches.
- When ffmpeg fails, the phone gets its message, which can name files on the laptop.
- The page's policy allows inline scripts, so the page's own escaping is all that stops a song's name from running as code.
