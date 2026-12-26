"""A whole song played in the real window: picked, counted in, played by mpv, scored by the judge from made-up ears, paused, slowed
and kept. It runs on window.py's private display, with its stand-ins, and mpv into no sound device.

    python golden/app/gig.py APP GUARD SCRATCH      (as window.py; about a minute)
"""

import json
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it

APP = str(window.APP)
REPO = window.BLOOD.parent


def main():
    was = window.session()
    result = {}
    with Desk() as desk:
        c = life.Case("gig")
        c.env["RIG_QUANTUM"] = "128"
        ears = None
        try:
            gig_world.make(c.dir, APP, REPO)
            gig_world.quiet_mpv(c.dir / "bin")
            notes = gig_world.plan(gig_world.song(APP, REPO, c.dir, "made-alpha"))
            find = lambda: next(iter(list(c.dir.glob("fcb-gig-*.sock")) + list(window.RUN.glob("fcb-gig-*.sock"))))
            ears = gig_world.Ears(c.dir / "judge.sock", notes, find)
            records = c.dir / ".config/guitarmood/gig/records.json"
            look = sys.argv[4] if len(sys.argv) > 4 else "forge"
            m = Mood(desk, "gig", f"look={look}", "made-up=0", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            state = json.loads((c.dir / "state.json").read_text())
            (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock")}))
            desk.click(window.BAR["Gig"], 18)
            ok("Gig opens", m.until("at gig |"), m.at())
            time.sleep(1.5)
            desk.picture("gig-list")
            began = time.monotonic()
            desk.key("Return")
            player = None
            time.sleep(1.2)
            desk.picture("gig-count")
            slowed = False
            at = 0
            while at < 6.5 and time.monotonic() - began < 20:
                time.sleep(0.005)
                try:
                    player = player or gig_world.Mpv(find())
                    at = player.get("time-pos") or 0
                    if not slowed and at > 3.2:
                        slowed = True
                        desk.key("comma")
                except (OSError, StopIteration, ValueError):
                    player = None
            ok("comma plays the song slower", player and abs((player.get("speed") or 0) - 0.95) < 1e-6, player and player.get("speed"))
            ok("and keeps the record's pitch", player and "scaletempo2" in json.dumps(player.get("af")), player and player.get("af"))
            desk.picture("gig-playing")
            desk.key("space")
            time.sleep(0.5)
            desk.picture("gig-paused")
            ok("a pause keeps the ears", not any(x in ("quit", "gone") for x in ears.said), ears.said)
            desk.key("space")
            end = time.monotonic() + 40
            before = records.read_text()
            while time.monotonic() < end and records.read_text() == before:
                time.sleep(0.1)
            time.sleep(0.6)
            desk.picture("gig-landing")
            time.sleep(2.5)
            desk.picture("gig-done")
            kept = json.loads(records.read_text())
            (SCRATCH / "records.json").write_text(records.read_text())
            result["records"] = kept
            ok("one record, one run", len(kept["records"]) == 1 and len(kept["runs"]) == 1, kept)
            ok("what else was in the file stays", kept.get("other") == 1 and kept.get("prefs") == {"level": 5, "speed": 95}, kept)
            ok("the judge listened, then left", ears.said[:1] == ["judge 1.0"] and "speed 0.95" in ears.said and ears.said[-1] in ("quit", "gone"), ears.said)
            result["sounds"] = (c.dir / "bin/sounds").read_text().splitlines() if (c.dir / "bin/sounds").exists() else []
            result["memory, MB"] = m.memory()
            ok("no player is left", not [x for x in window.left(c) if "mpv" in x], window.left(c))
            m.p.terminate()
            ok("it ends", m.ends(12) == 0)
            time.sleep(0.5)
            ok("nothing is left", not window.left(c), window.left(c))
        finally:
            if ears:
                ears.close()
            c.close()
    ok("the user session's environment is as it was", window.session() == was)
    print(json.dumps(result))
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
