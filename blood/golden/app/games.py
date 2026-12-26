"""The mini-games in the real window: Note Hunt started from the pedal and played by a sweep of every note, Shape Shifter the same
way, and 24 beats of Pocket on its own click. On window.py's private display, with its stand-ins, and mpv into no sound device.

    python golden/app/games.py APP GUARD SCRATCH      (as window.py; about a minute)
"""

import json
import subprocess
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it
from alsa_midi import ProgramChangeEvent

sys.path.insert(0, str(window.BLOOD.parent / "guitarmood/src/guitarmood"))
import minigames  # noqa: E402

STOP_AT = [b for b in minigames.beat_plan(75.0) if not b["count"]][23]["t"] + 0.3


def main():
    was = window.session()
    result = {}
    with Desk() as desk:
        c = life.Case("games")
        window.plug(c)
        c.env["RIG_QUANTUM"] = "128"
        c.env["SHORTS_CAPTURE"] = f"{sys.executable} {window.HERE}/recorder.py {c.dir}/recorded"
        ears = None
        try:
            gig_world.make(c.dir, str(window.APP), window.BLOOD.parent)
            gig_world.quiet_mpv(c.dir / "bin")
            scores = c.dir / ".config/guitarmood/minigames.json"
            scores.parent.mkdir(parents=True, exist_ok=True)
            scores.write_text(json.dumps({"best": {"hunt": {"score": 1, "key": "hunt"}}, "mine": 1}, indent=1))
            find = lambda: next(iter(list(c.dir.glob("fcb-games-*.sock")) + list(window.RUN.glob("fcb-games-*.sock"))))
            ears = gig_world.Ears(c.dir / "judge.sock", gig_world.strokes(minigames.beat_plan(75.0)), find, sweep=True)
            m = Mood(desk, "games", f"look={sys.argv[4] if len(sys.argv) > 4 else 'forge'}", "made-up=0", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            ok("the pedal is up", m.until("pedal true", 8), m.at())
            state = json.loads((c.dir / "state.json").read_text())
            (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock")}))
            desk.click(window.BAR["Gig"], 18)
            ok("Gig opens", m.until("at gig |"), m.at())
            time.sleep(1.2)
            desk.click(878, 370)
            ok("its Note Hunt card opens the games", m.until("at learn/games |", 3), m.at())
            time.sleep(0.5)
            desk.picture("games-pick")

            def switch(sw):
                c.client.event_output(ProgramChangeEvent(channel=15, value=90 + sw - 1), port=c.port)
                c.client.drain_output()

            def rounds():
                return json.loads(scores.read_text()).get("rounds", [])

            def ended(n, what):
                end = time.monotonic() + 3
                while len(rounds()) < n and time.monotonic() < end:
                    time.sleep(0.05)
                ok(f"{what} is kept", len(rounds()) == n, rounds())

            switch(1)
            time.sleep(1.2)
            desk.picture("games-count")
            time.sleep(8)
            desk.picture("games-hunt")
            switch(4)
            ended(1, "Note Hunt")
            time.sleep(1.5)
            desk.picture("games-hunt-end")
            desk.key("Right")
            desk.key("Return")
            deadline = time.monotonic() + 40
            click = None
            while time.monotonic() < deadline:
                try:
                    click = click or gig_world.Mpv(find())
                    if (click.get("time-pos") or 0) >= STOP_AT:
                        break
                except (OSError, StopIteration, ValueError):
                    click = None
                time.sleep(0.01)
            desk.picture("games-pocket")
            switch(4)
            ended(2, "Pocket")
            time.sleep(1.5)
            desk.picture("games-pocket-end")
            desk.key("Right")
            desk.key("Return")
            time.sleep(9)
            desk.picture("games-shapes")
            desk.key("Escape")
            ended(3, "Shape Shifter")
            kept = json.loads(scores.read_text())
            (SCRATCH / "minigames.json").write_text(scores.read_text())
            result["rounds"] = kept["rounds"]
            ok("the games, in order", [r["game"] for r in kept["rounds"]] == ["hunt", "pocket", "shapes"], kept["rounds"])
            ok("what else was in the file stays", kept.get("mine") == 1)
            ok("the best is the round's", kept["best"]["hunt"]["score"] == max(1, kept["rounds"][0]["score"]), kept["best"])
            ok("Pocket hears rigd's ears, once", ears.said.count("judge 1.0") == 1 and sum(x in ("quit", "gone") for x in ears.said) == 1, ears.said)
            took = (c.dir / "recorded").read_text().split()
            # it's killed (D148), so it can't write its own "off": look whether one still runs, while the window is open
            runs = subprocess.run(["pgrep", "-af", f"{window.HERE}/recorder.py {c.dir}/recorded"], capture_output=True, text=True).stdout.split("\n")[:-1]
            ok("the others a recorder each, which is stopped", [x for x in took if x == "on"] == ["on", "on"] and not runs, (took, runs))
            ok("and notes are read in it", kept["rounds"][0]["hits"] + kept["rounds"][0]["wrong"] > 5, kept["rounds"][0])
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
