# The phone page's server

The HTTP side of `guitarmood/src/guitarmood/remote.py` in Blood: the token, the page, the state, the event stream, the actions'
way in and a Take's bytes. What an action does, what the state holds and the QR code are in `app/phone.blood`, and the phone's copies of
Takes in `filming/hands/phone.blood`.

`remote` is the part without sockets: heads, tokens, ranges, bodies. `remote.app` is the program, on one thread:
`phone-server HOST PORT PAGE`. HOST is a numeric address, and port 0 is any free one.

## The lines

| To the server | |
|---|---|
| `pair` | codes for one use in place of the token (below); again, and every phone is out |
| `token TOKEN` | who may come in, as today; without this or `pair`, nobody |
| `state JSON` | the newest snapshot; the first one opens the door |
| `answer ID JSON` | an action's answer |
| `media ID file TYPE PATH`, `none`, `error "why"`, `drop` | a Take's file, or why not |
| `stop`, or the end of stdin | ends it and every open stream |

| From the server | |
|---|---|
| `listening PORT` | the first line |
| `code CODE` | the code for the QR, which replaces the last one |
| `ask ID {"action": …, "arg": …}` | an action from the phone, to answer within 3 s |
| `media ID TAKE` | which file is it |
| `stream 1`, `stream -1` | a phone came or went |

The token comes in on stdin: any program on the laptop can read another's arguments.

## Codes for one use

After `pair`, the QR holds `http://HOST:PORT/?c=CODE`. A phone that opens it gets a cookie and the page, and the code is spent: the
server sends the next one for the QR at once, and also after 10 minutes. The cookie lasts 12 hours, or until the phone has been away for
30 minutes. An open page counts as being there. Eight phones at most. The page is unchanged: it lands on `/?t=paired`, a word that
opens nothing.

The caller redraws the QR at every `code`. An app that previews a scanned link spends the code, and the QR's next one works.

## Checks

On 127.0.0.1, with made-up data. From `blood/`, with `PYTHONPATH=..:../guitarmood/src`:

```
blood test remote
blood build remote.app.main -o remote/app/phone-server
python remote/side/compare.py       the same bytes to the old server and this one (a minute or more: this one takes 60 requests a second)
python remote/side/limits.py        silence, crowds and GuitarMood's end (35 s)
python remote/side/attack.py        everything a stranger, another site or a phone gone wild may try (40 s)
python remote/side/pairing.py       one-use codes, also in a headless Chromium when there is one (15 s)
cd ../guitarmood && PYTHONPATH=..:src:../blood/remote/side python -m pytest -p blood_server tests/test_remote.py
```

The last one puts this server under GuitarMood's own tests of the phone page.

## Stricter than the old server

- A refused POST's body is thrown away. The old server reads it as the next request.
- A header line without a name is a 400. The old server drops the lines from there on.
- 64 connections at most, and 30 s to finish a request. The old server starts a thread for each and waits forever.
- It answers only to its own address and its own page (`Host`, `Origin`). Another site open on the phone could otherwise press with the
  phone's cookie. The old server needs its token in every address, so there another site gets nowhere without it.
- 60 connections and requests a second after a burst of 120, 10 actions a second after 20, and 4 Takes looked up at a time. The rest waits
  or is told to. The program runs at the lowest priority.
- A phone has 4 open pages at most, and one that takes nothing for a minute is let go.
- The page's own script is the only one that may run, by its hash, and no other site can show the page in a frame.

## Weak spots in both

None lets anyone in without the token or a cookie.

- The page is plain HTTP. Whoever can listen in on the network can read the token, which works until OFF, or copy a cookie, which ends.
- `GUITARMOOD_REMOTE_TOKEN` takes any token, also a short one. It's meant for benches.
- When ffmpeg fails, the phone gets its message, which can name files on the laptop.
- In the old server only: the page's policy allows inline scripts, so the page's own escaping is all that stops a song's name from running
  as code. The page escapes every name (attack.py, in a real browser).
