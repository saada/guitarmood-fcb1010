"""Going through a song in the real window: back a bit, sections, Repeat, the song's line by mouse, playing and paused, many jumps in a row, slower,
near the end and at the start. mpv plays into nothing and made-up ears play along; no jump may leave the two apart, and the run is no record.
At the size of the owner's screen (2376x1296 at 1.6), with a picture of each state.

    python golden/app/gig_skip.py APP GUARD SCRATCH      (as window.py; about 80 s)
"""

import json
import sys
import time

import window
from window import Desk, Mood, ok
import gig_world
import learn
import life  # window.py found it


def main():
    with Desk() as desk:
        desk.tell("output", "HEADLESS-1", "resolution", "3802x2074", "scale", "1.6")
        c = life.Case("skip")
        window.plug(c)
        c.env["RIG_QUANTUM"] = "128"
        ears = None
        try:
            learn.world(c.dir)
            uv = c.dir / "bin/uv"  # else the app fetches the song tools into this empty home
            uv.write_text("#!/bin/sh\nexit 1\n")
            uv.chmod(0o755)
            packet = gig_world.song(window.APP, window.BLOOD.parent, c.dir, "made-alpha")
            bars, end = packet["loaded"]["bars"], packet["loaded"]["end"]
            parts = packet["loaded"]["parts"]
            print("parts", parts, "bars", bars, "end", end)
            find = lambda: next(iter(list(c.dir.glob("fcb-gig-*.sock")) + list(window.RUN.glob("fcb-gig-*.sock"))))
            ears = gig_world.Ears(c.dir / "judge.sock", gig_world.plan(packet), find)
            records = c.dir / ".config/guitarmood/gig/records.json"
            look = sys.argv[4] if len(sys.argv) > 4 else "forge"
            m = Mood(desk, "skip", f"look={look}", "made-up=0", "open=gig", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            state = json.loads((c.dir / "state.json").read_text())
            (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock")}))
            time.sleep(1.5)
            desk.key("Return")
            player = None

            def at():
                nonlocal player
                try:
                    player = player or gig_world.Mpv(find())
                    return player.get("time-pos") or 0.0
                except (OSError, StopIteration, ValueError):
                    player = None
                    return 0.0

            def plays_to(t, limit=20):
                stop = time.monotonic() + limit
                while time.monotonic() < stop:
                    if at() >= t and not player.get("pause"):
                        return True
                    time.sleep(0.01)
                return False

            def lands(what, low, high):
                time.sleep(0.35)
                x = at()
                ok(what, low <= x <= high and player.get("pause"), x)

            ok("the song plays", plays_to(3.0))
            # the record's guitar, by keys, while it plays: no new graph, no stop, and the song's place goes on with the clock
            def ahead():
                """The song's place against the clock: mpv says it in steps of a block, so the furthest of a third of a second."""
                stop, out = time.monotonic() + 0.35, -1e9
                while time.monotonic() < stop:
                    out = max(out, at() - time.monotonic())
                return out

            graph, was = player.get("lavfi-complex"), ahead()
            ok("the record's guitar is there, and silent", "volume@guitar=0.0000" in json.dumps(player.get("af")) and graph, player.get("af"))
            for _ in range(4):
                desk.key("equal")
            desk.key("minus")
            time.sleep(0.6)
            drift = ahead() - was
            ok("turning it holds nothing up", abs(drift) < 0.015 and player.get("lavfi-complex") == graph and not player.get("pause"), drift)
            desk.picture("guitar-30")
            print("drift", drift)
            ok("it's kept", json.loads(records.read_text())["prefs"] == {"level": 5, "speed": 100, "guitar": 30}, records.read_text())
            ok("the song plays on", plays_to(7.5))
            desk.key("Left")
            lands("Left goes back about five seconds, less a beat", 1.0, 3.6)
            ok("the guitar comes along", "volume@guitar=0.3000" in json.dumps(player.get("af")), player.get("af"))
            desk.picture("skip-back")
            ok("and plays on after the count", plays_to(4.5, 6))
            desk.key("shift", "Right")
            lands("Shift+Right goes to the next section", parts[1]["t"] - 0.8, max(parts[-1]["t"], 0.0))
            ok("and plays on", plays_to(at() + 1.0, 6))
            desk.key("space")
            time.sleep(0.4)
            for _ in range(5):
                desk.key("Left")
            lands("paused and five times back, it's the start", 0.0, 0.05)
            desk.picture("skip-paused")
            desk.key("space")
            ok("it resumes there", plays_to(0.5, 6))
            for k in ("Right", "Right", "Left", "Right", "Left"):
                desk.key(k)
            time.sleep(0.3)
            ok("five jumps in a row leave one song playing", plays_to(at() + 1.0, 6))
            for _ in range(4):
                desk.key("comma")
            # the line: a drag over the middle of the song repeats those bars. hands.py counts on a 1200x700 display
            y = (1296 - LINE_Y) * 700 / 1296
            x = lambda t: (EDGE + (2376 - 2 * EDGE) * t / end) * 1200 / 2376
            a, b = bars[len(bars) // 2], bars[len(bars) // 2 + 2]
            desk.drag(x(a), y, x(b), y)
            lands("a drag on the line goes to its start", a - 1.0, a)
            tops, last, stop, went = [], 0.0, time.monotonic() + 24, False
            while time.monotonic() < stop and len(tops) < 2:
                now = at()
                if now < last - 1:
                    tops.append(last)
                last = now
                if len(tops) == 1 and now > a + 1.5 and not went:
                    went = True
                    desk.picture("skip-repeat")
                time.sleep(0.01)
            ok("and repeats up to its end, slower too", len(tops) == 2 and all(b < t < b + 0.6 for t in tops), tops)
            ok("at the slower speed", abs(player.get("speed") - 0.8) < 1e-6, player.get("speed"))
            desk.picture("skip-slower")
            desk.key("n")
            time.sleep(0.3)
            ok("N plays it at its own speed again, and nothing else", abs(player.get("speed") - 1.0) < 1e-6 and at() < b + 0.6, player.get("speed"))
            before = records.read_text()
            desk.key("r")
            time.sleep(0.2)
            desk.click(x(end - 0.2), y)
            lands("a click near the end lands before the record's own", 17.0, 19.0)
            stop = time.monotonic() + 15
            while time.monotonic() < stop and records.read_text() == before:
                time.sleep(0.1)
            time.sleep(3)
            desk.picture("skip-end")
            kept = json.loads(records.read_text())
            ok("the run is kept as a part of the song, and is no record", kept["records"] == {} and len(kept["runs"]) == 1 and kept["runs"][0].get("partial"), kept)
            ok("the judge listened all along", ears.said[:1] == ["judge 1.0"] and not any(x in ("quit", "gone") for x in ears.said[:-1]), ears.said)
            print("run", kept["runs"][0], "\nsounds", (c.dir / "bin/sounds").read_text().count("\n"))
            m.p.terminate()
            ok("it ends", m.ends(12) == 0)
            time.sleep(0.5)
            ok("nothing is left", not window.left(c), window.left(c))
        finally:
            if ears:
                ears.close()
            c.close()
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


LINE_Y, EDGE = 220, 21  # from the window's lower edge to the middle of the line, and its ends


if __name__ == "__main__":
    sys.exit(main())
