"""Practice in the real window: the stage, the loop on the highway, scored live from made-up ears, a new speed and another Section while it plays,
the metronome's page, today's plan, and the end of the day. On window.py's private display, with its stand-ins and mpv into no sound device.

    python golden/app/learn.py APP GUARD SCRATCH      (as window.py; under a minute)
"""

import json
import shutil
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it

REPO = window.BLOOD.parent


def world(home):
    """Two Sections of gig_world's made-up song with a tab, the second with a preset and a pitch, and a guitar that says nothing."""
    gig_world.make(home, str(window.APP), REPO)
    gig_world.quiet_mpv(home / "bin")
    shorts = home / "Music/fcb-rig/shorts"
    record = str(home / "Projects/shorts/records/made-alpha.flac")
    a = {"name": "Alpha riff", "record": record, "cue": 1.0, "first_note": 2.0, "end": 8.0}
    b = {"name": "Alpha verse", "record": record, "cue": 6.0, "first_note": 7.0, "end": 14.0, "sound": {"pc": 7, "bank": 1, "switch": 2, "name": "Made Up"}, "pitch_st": -3}
    for name, s in (("alpha-riff", a), ("alpha-verse", b)):
        (shorts / f"sections/{name}.json").write_text(json.dumps(s | {"id": name}, indent=1))
    (shorts / "section.json").write_text(json.dumps(a, indent=1))
    sys.path[:0] = [str(REPO)]
    import practice_coach as pc
    beats = [round(0.5 * k, 3) for k in range(40)]
    for s in (a, b):
        f = pc._grid_file(s, shorts / "grids")
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": s["first_note"], "steady": True}))
    # a second of silence at a time, as pw-record gives it
    p = home / "bin/pw-record"
    p.write_text("#!/bin/bash\nexec ffmpeg -loglevel error -re -f lavfi -i anullsrc=r=48000:cl=mono -f f32le -\n")
    p.chmod(0o755)
    for name in ("pactl", "aseqdump"):
        p = home / "bin" / name
        p.write_text(f'#!/bin/sh\necho "{name} $@" >> "{home}/bin/asked"\n' + ("exec sleep 60\n" if name == "aseqdump" else ""))
        p.chmod(0o755)
    return shorts


def main():
    was = window.session()
    with Desk() as desk:
        c = life.Case("learn")
        ears = None
        try:
            shorts = world(c.dir)
            sock = lambda: next(iter(list(c.dir.rglob("fcb-practice.sock")) + list(window.RUN.glob("fcb-practice.sock"))))
            notes = gig_world.plan(gig_world.song(str(window.APP), REPO, c.dir, "made-alpha"))
            ears = gig_world.Ears(c.dir / "judge.sock", [n for n in notes if n[0] > 1.5], sock)
            m = Mood(desk, "learn", "look=forge", "made-up=0", "open=learn-stage", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            state = json.loads((c.dir / "state.json").read_text())
            (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock"), "pitch": 2}))
            ok("Practice's page opens", m.until("at learn stage |"), m.at())
            time.sleep(1.0)
            desk.picture("learn-stopped")
            kept = lambda: json.loads((shorts / "practice-state.json").read_text())
            desk.key("p")
            ok("P plays it", m.until("says Practice 50 %", 4), m.at())
            time.sleep(5.0)
            desk.picture("learn-highway")
            # live_bridge.py opens its ears at 1.0 and then says the speed: _speed at 184, JudgeWorker at 433, the change at 696
            ok("the judge listens, at the loop's speed", "\n".join(ears.said).split("\n") == ["judge 1.0", "speed 0.5"], ears.said)
            for _ in range(6):
                desk.key("equal")
            time.sleep(0.8)
            ok("six presses are 30 % faster", list(kept().get("speeds", {}).values()) == [0.8], kept())
            ok("the player went faster with them", abs(gig_world.Mpv(sock()).get("speed") - 0.8) < 1e-6)
            time.sleep(1.5)
            desk.picture("learn-faster")
            desk.key("Escape")
            time.sleep(0.6)
            desk.picture("learn-numbers")
            m.p.terminate()
            m.ends(12)
            m = Mood(desk, "metronome", "look=forge", "made-up=0", "open=metronome", case=c)
            m.until("rig live", 15)
            time.sleep(1.0)
            desk.picture("metronome")
            m.p.terminate()
            m.ends(12)
            m = Mood(desk, "plan", "look=forge", "made-up=0", "open=plan", case=c)
            m.until("rig live", 15)
            time.sleep(1.5)
            desk.picture("plan")
            print(json.dumps({"memory, MB": m.memory(), "ears": ears.said[:8], "state": kept()}))
            m.p.terminate()
            ok("it ends", m.ends(12) == 0)
            time.sleep(0.5)
            ok("nothing is left", not window.left(c), window.left(c))
        finally:
            if ears:
                ears.close()
            shutil.copytree(c.dir / "Music/fcb-rig/shorts", SCRATCH / "shorts", dirs_exist_ok=True)
            c.close()
    ok("the user session's environment is as it was", window.session() == was)
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
