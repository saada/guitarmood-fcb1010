"""What Gig says when a song can't go on, in the real window: no tab, no record, the rig's ears gone in the middle, and the app closed
in the middle and at the very end. After every end either the score is kept or the next start says which song was cut off.

    python golden/app/gig_ends.py APP GUARD SCRATCH      (as window.py; about 100 s)
"""

import json
import subprocess
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it

APP, REPO = str(window.APP), window.BLOOD.parent


def main():
    with Desk() as desk:
        c = life.Case("gig")
        window.plug(c)
        c.env["RIG_QUANTUM"] = "128"
        ears = None
        try:
            gig_world.make(c.dir, APP, REPO)
            gig_world.quiet_mpv(c.dir / "bin")
            uv = c.dir / "bin/uv"  # else the app fetches the song tools into this empty home
            uv.write_text("#!/bin/sh\nexit 1\n")
            uv.chmod(0o755)
            # nobody can write gamma's tab down, and nothing is fetched to try
            (c.dir / "bin/uv").write_text("#!/bin/sh\nexit 1\n")
            (c.dir / "bin/uv").chmod(0o755)
            notes = gig_world.plan(gig_world.song(APP, REPO, c.dir, "made-alpha"))
            find = lambda: next(iter(list(c.dir.glob("fcb-gig-*.sock")) + list(window.RUN.glob("fcb-gig-*.sock"))))
            gig = c.dir / ".config/guitarmood/gig"
            records, marker = gig / "records.json", gig / "playing.txt"
            runs = lambda: len(json.loads(records.read_text())["runs"])

            def opened(name):
                m = Mood(desk, name, "look=forge", "made-up=0", case=c)
                ok(f"{name}: the rig is live", m.until("rig live", 15), m.at())
                state = json.loads((c.dir / "state.json").read_text())
                (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / f"{name}.sock")}))
                desk.click(window.BAR["Gig"], 18)
                ok(f"{name}: Gig opens", m.until("at gig |"), m.at())
                time.sleep(1.5)
                return m

            def pos_after(s, limit=30):
                end, p = time.monotonic() + limit, None
                while time.monotonic() < end:
                    try:
                        p = p or gig_world.Mpv(find())
                        if (p.get("time-pos") or 0) >= s:
                            return p
                    except (OSError, StopIteration, ValueError):
                        p = None
                    time.sleep(0.005)

            def shut(m):
                m.p.terminate()
                ok("it ends", m.ends(12) == 0)

            m = opened("first")
            ears = gig_world.Ears(c.dir / "first.sock", notes, find)
            desk.key("Right")
            desk.key("Right")
            desk.key("Return")
            time.sleep(3)
            desk.picture("no-tab")
            # a real tab, by its path: the button, the box, Read it
            desk.click(117, 497)
            time.sleep(0.5)
            desk.picture("add-a-tab")
            desk.click(200, 545)
            subprocess.run(["wtype", "-s", "60", f"{window.HERE}/files/riff.gp5", "-s", "60"], env=desk.env, check=True)
            desk.key("Return")
            time.sleep(1.5)
            desk.picture("tab-tracks")
            record = c.dir / "Projects/shorts/records/made-beta.flac"
            aside = record.with_name("aside")
            record.rename(aside)
            desk.key("Left")
            desk.key("Return")
            time.sleep(1.5)
            desk.picture("no-record")
            aside.rename(record)
            desk.key("Left")
            desk.key("Return")
            ok("a song plays", pos_after(4))
            ok("the song on is noted", marker.exists())
            ears.close()
            time.sleep(1.0)
            desk.picture("rig-stopped")
            p = gig_world.Mpv(find())
            ok("the record waits when the rig stops", p.get("pause") is True, p.get("pause"))
            (c.dir / "first.sock").unlink()
            ears = gig_world.Ears(c.dir / "first.sock", [n for n in notes if n[0] > p.get("time-pos")], find)
            desk.key("space")
            time.sleep(4)
            ok("and goes on with new ears", ears.said[:1] == ["judge 1.0"] and p.get("pause") is False, ears.said)
            desk.picture("rig-back")
            shut(m)
            ears.close()
            ok("closed in the middle: no score, and it's noted", runs() == 0 and marker.exists())
            m = opened("second")
            desk.picture("closed-in-the-middle")
            ok("said once", not marker.exists())
            ears = gig_world.Ears(c.dir / "second.sock", notes, find)
            desk.key("Return")
            ok("the song plays again", pos_after(1))
            # its marker goes in the moment the score is written, and the app is closed right then
            last = time.monotonic() + 40
            while marker.exists() and time.monotonic() < last:
                pass
            shut(m)
            ok("closed as the song ended: its score is kept", runs() == 1 and not marker.exists(), (runs(), marker.exists()))
            time.sleep(0.5)
            ok("nothing is left", not window.left(c), window.left(c))
        finally:
            if ears:
                ears.close()
            c.close()
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
