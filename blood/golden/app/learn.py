"""Practice in the real window: the stage, the loop on the highway, scored live from made-up ears, a new speed and another Section while it plays,
the metronome's page, today's plan, and the end of the day. On window.py's private display, with its stand-ins and mpv into no sound device.

    python golden/app/learn.py APP GUARD SCRATCH [pedal|alone|one]      (as window.py; under a minute)

`pedal`: the pedal's Learn bank with the drill, wait mode, and the end of the day.
`alone`: the metronome without a record and with one, by its keys, with a stand-in for its audio client. How it sounds is check_session.sh's `alone`.
`one`: one thing plays at a time (app/one_plays.blood): Practice, a song in Gig and Practice again, counted as players that aren't paused.
"""

import json
import re
import shutil
import subprocess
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
    # a second of silence at a time, as pw-record gives it. With `hush` there it writes nothing more, like one whose link is gone (D148)
    p = home / "bin/pw-record"
    p.write_text(f"#!/bin/bash\nffmpeg -nostdin -loglevel error -re -f lavfi -i anullsrc=r=48000:cl=mono -f f32le - & p=$!\nwhile [ ! -e {home}/hush ]; do sleep 0.1; done\nkill $p\nexec sleep 600\n")
    p.chmod(0o755)
    for name in ("pactl", "aseqdump"):
        p = home / "bin" / name
        p.write_text(f'#!/bin/sh\necho "{name} $@" >> "{home}/bin/asked"\n' + ("exec sleep 60\n" if name == "aseqdump" else ""))
        p.chmod(0o755)
    return shorts


def scored(shorts):
    """The notes of four passes whose third bar was the weak one, as practice_coach.py keeps them, for the drill."""
    s = json.loads((shorts / "section.json").read_text())
    folder = shorts / "passes/alpha-riff"
    folder.mkdir(parents=True, exist_ok=True)
    t = [2.0 + 0.5 * i for i in range(12)]
    good = [i // 4 != 2 for i in range(12)]
    for k in range(4):
        (folder / f"2026010{k + 1}-100000.notes.json").write_text(json.dumps({
            "v": 1, "pass": f"2026010{k + 1}-100000", "key": f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}", "loop": None, "speed": 0.8, "score": 70.0, "clean": False, "pitch_ok": 0.95,
            "latency_ms": 20.0, "latency_confidence": 0.5, "t": t, "bar": [i // 4 for i in range(12)], "beat": [i % 4 + 1.0 for i in range(12)], "midi": [45] * 12,
            "ms": [2.0 if g else None for g in good], "ok": [True if g else None for g in good], "played": [45 if g else None for g in good]}))


def pedal(desk):
    c = life.Case("pedal")
    window.plug(c)
    ears = None
    try:
        shorts = world(c.dir)
        scored(shorts)
        sock = lambda: next(iter(list(c.dir.rglob("fcb-practice.sock")) + list(window.RUN.glob("fcb-practice.sock"))))
        ears = gig_world.Ears(c.dir / "judge.sock", [], sock)
        m = Mood(desk, "pedal", "look=forge", "made-up=0", "open=learn-stage", case=c)
        ok("the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        (c.dir / "state.json").write_text(json.dumps(json.loads((c.dir / "state.json").read_text()) | {"ears": str(c.dir / "judge.sock")}))
        ok("Practice's page opens", m.until("at learn stage |"), m.at())
        time.sleep(1.0)

        def press(bank, sw):
            """The pedal's own address, as fcb_router.py's map has it: SW1-5 a Program change, SW6-10 a CC with the bank in it."""
            e = window.ProgramChangeEvent(channel=15, value=10 * bank + sw - 1) if sw < 6 else window.ControlChangeEvent(channel=15, param=96 + sw, value=bank)
            c.client.event_output(e, port=c.port)
            c.client.drain_output()
        kept = lambda what: next(iter(json.loads((shorts / "practice-state.json").read_text()).get(what, {}).values()), None) if (shorts / "practice-state.json").exists() else None

        def soon(good, limit=5.0):
            end = time.monotonic() + limit
            while time.monotonic() < end:
                try:
                    if good():
                        return True
                except (OSError, StopIteration, ValueError):
                    pass
                time.sleep(0.02)
            return False
        # ---- the drill, from its key
        desk.key("l")
        ok("L loops the weak bar", soon(lambda: kept("loops") == [2, 2]), kept("loops"))
        ok("and it plays", soon(lambda: gig_world.Mpv(sock()).get("time-pos") is not None), m.at())
        time.sleep(1.0)
        desk.picture("drill")
        # ---- the pedal's Learn bank
        was = kept("speeds") or 0.5
        press(LEARN, 3)
        ok("SW3 is faster", soon(lambda: kept("speeds") == round(was + 0.05, 2)), (was, kept("speeds")))
        press(LEARN, 2)
        ok("SW2 is slower", soon(lambda: kept("speeds") == was), (was, kept("speeds")))
        press(LEARN, 4)
        ok("SW4 goes from the drill to the chain", soon(lambda: "hain" in m.at()), m.at())
        time.sleep(1.0)
        press(LEARN, 4)
        ok("SW4 again plays the whole Section", soon(lambda: "loops" not in json.loads((shorts / "practice-state.json").read_text()) or kept("loops") is None), kept("loops"))
        # ---- wait mode: nobody plays, so the record stands still at its first note
        soon(lambda: gig_world.Mpv(sock()).get("time-pos") is not None)
        time.sleep(0.5)
        waits = lambda: json.loads((shorts / "live-state.json").read_text()).get("wait") is True
        for _ in range(4):  # a pass that just ended has its result over the highway: "Again" closes that
            desk.click(590, 58)
            if soon(waits, 1.0):
                break
            desk.click(467, 480)
        ok("Wait for me is on", waits())
        still = lambda: gig_world.Mpv(sock()).get("pause")
        ok("it waits at a note", soon(lambda: still() is True, 9.0), (ears.said[-3:], m.at()))
        time.sleep(1.5)
        at = gig_world.Mpv(sock()).get("time-pos")
        ok("and goes on waiting", still() is True)
        desk.picture("waiting")
        notes = gig_world.plan(gig_world.song(str(window.APP), REPO, c.dir, "made-alpha"))
        first = max(n for n in notes if n[0] + 0.05 < at)  # it stops once the note's window has closed
        print(f"it stands at {at:.3f} s, its note at {first[0]:.3f} s")
        ears.by_hand.append(first[1] + 1)
        time.sleep(0.5)
        ok("a wrong note doesn't let it go", still() is True)
        t0 = time.monotonic()
        ears.by_hand.append(first[1])
        ok("the right one does", soon(lambda: not still() or gig_world.Mpv(sock()).get("time-pos") > at + 0.01, 1.5))
        print(f"it goes on {time.monotonic() - t0:.2f} s after the right note")
        ok("and it stops at the next", soon(lambda: still() is True and gig_world.Mpv(sock()).get("time-pos") > at + 0.05, 6.0))
        desk.click(590, 58)
        ok("leaving the mode lets it go", soon(lambda: still() is False, 1.5))
        time.sleep(2.5)
        ok("and it doesn't stop any more", still() is False)
        press(LEARN, 5)
        ok("SW5 plays the next Section", soon(lambda: "Alpha verse" in m.at() or "verse" in (shorts / "section.json").read_text()), m.at())
        # ---- the end of the day
        def taps():
            for _ in range(3):
                press(1, 10)
                time.sleep(0.4)
        taps()
        ok("three taps of the tuner count down", m.until("at day |", 3), m.at())
        desk.picture("day-countdown")
        press(1, 2)
        time.sleep(0.5)
        ok("a switch keeps the day going", "at day |" not in m.at() and "rig live" in m.at(), m.at())
        time.sleep(2.0)
        taps()
        ok("three more end it", m.until("rig off", 14), m.at())
        ok("the loop has stopped", soon(lambda: not list(c.dir.rglob("fcb-practice.sock")) or still() is None), m.at())
        time.sleep(2.0)
        desk.picture("day-recap")
        ok("the recap is up", "at day |" in m.at(), m.at())
        m.p.terminate()
        ok("it ends", m.ends(12) == 0)
        time.sleep(0.5)
        ok("nothing is left", not window.left(c), window.left(c))
    finally:
        if ears:
            ears.close()
        shutil.copytree(c.dir / "Music/fcb-rig/shorts", SCRATCH / "shorts", dirs_exist_ok=True)
        c.close()


CLICK = '''#!/usr/bin/env python3
"""As `rigd metronome`: it writes down what it's told, and says where its beats are."""
import os, sys, time
f = open(os.environ["HOME"] + "/bin/clicks", "a", buffering=1)
print("ready", flush=True)
bpm, bar, from_ = 0.0, 4, 0.0
for line in sys.stdin:
    w = line.rstrip("\\n").split("\\t")
    now = time.monotonic()
    if w[0] != "where":
        f.write(f"{now:.3f} {' '.join(w)}\\n")
    if w[0] == "beat":
        if not bpm:
            from_ = now
        bpm, bar = float(w[1]) or bpm, int(w[2])
    if w[0] == "stop":
        bpm = 0.0
    if w[0] == "where" and bpm:
        k = int((now - from_) * bpm / 60)
        print(f"beat\\t{from_ + k * 60 / bpm}\\t{k % bar}\\t{bpm}", flush=True)
'''


def alone(desk):
    app = SCRATCH / "app/app"  # with the stand-in beside it
    app.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(window.APP, app)
    (app.parent / "app-click").write_text(CLICK.replace("/usr/bin/env python3", sys.executable))
    (app.parent / "app-click").chmod(0o755)
    window.APP = app
    c = life.Case("alone")
    window.plug(c)
    try:
        shorts = world(c.dir)
        log = c.dir / "bin/clicks"
        said = lambda: [x.split(" ", 1)[1].strip() for x in log.read_text().splitlines()] if log.exists() else []
        kept = lambda: json.loads((shorts / "practice-state.json").read_text()) if (shorts / "practice-state.json").exists() else {}

        def soon(good, limit=5.0):
            end = time.monotonic() + limit
            while time.monotonic() < end:
                if good():
                    return True
                time.sleep(0.02)
            return False
        m = Mood(desk, "alone", "look=forge", "made-up=0", "open=metronome", case=c)
        ok("the rig is live", m.until("rig live", 15), m.at())
        time.sleep(1.5)
        ok("nothing sounds before it's asked for", said() == [], said())
        t = time.monotonic()
        desk.key("m")
        ok("M starts it", soon(lambda: any(x.startswith("beat 120.000 4 1 0 4") for x in said())), said())
        print(f"it was told to start {float(log.read_text().splitlines()[0].split()[0]) - t:.2f} s after the key was sent, sound first: {[x.split()[0] for x in said()]}")
        ok("its sound came before its beat", [x.split()[0] for x in said()][:2] == ["sound", "beat"], said())
        time.sleep(1.2)
        desk.picture("alone")
        for k in ("1", "2", "5"):
            desk.key(k)
        ok("a typed number", soon(lambda: said()[-1].startswith("beat 125.000")), said()[-3:])
        desk.key("Up")
        ok("Up is one more", soon(lambda: said()[-1].startswith("beat 126.000")), said()[-3:])
        desk.key("Prior")
        ok("Page Up is ten more", soon(lambda: said()[-1].startswith("beat 136.000")), said()[-3:])
        for _ in range(5):
            desk.key("t")
            time.sleep(0.4)
        n = len(said())
        bpm = float(said()[-1].split()[1])
        ok("T taps, and doesn't open the tuner", 60 <= bpm <= 135 and "metronome |" in m.at(), (said()[-5:], m.at()))
        ok("it's kept", soon(lambda: kept().get("click_beat", "").split()[0:1] == [f"{bpm:.0f}"]) and kept().get("click") == "on", kept())
        ok("and nothing started it anew", sum(x.startswith("sound") for x in said()) == 1 and "stop" not in said() and n == len(said()), said())
        gone = lambda: subprocess.run(["pgrep", "-f", str(app.parent / "app-click")], capture_output=True).returncode == 1
        # ---- the pedal: the owner's sounds, until its button is on
        playing = lambda: re.search(r"plays ([^|]*)", m.at())[1]
        foot = lambda bank, sw: (c.client.event_output(window.ProgramChangeEvent(channel=15, value=10 * bank + sw - 1), port=c.port), c.client.drain_output())
        n, sounds = len(said()), []
        for sw in (1, 4):
            foot(2, sw)
            time.sleep(1.0)
            sounds.append(playing())
        ok("the page open, SW1 and SW4 choose sounds, and the metronome doesn't notice", sounds[0] != sounds[1] and len(said()) == n, (sounds, said()[n:]))
        desk.click(*PEDAL_BUTTON)
        time.sleep(0.6)
        desk.picture("alone-pedal")
        for _ in range(5):
            foot(2, 4)
            time.sleep(0.5)
        ok("its button on, SW4 taps", soon(lambda: 112 <= float(said()[-1].split()[1]) <= 125), said()[-5:])
        bpm = float(said()[-1].split()[1])
        n = len(said())
        foot(2, 1)
        ok("SW1 stops it", soon(gone), said()[-3:])
        foot(2, 1)
        ok("and starts it", soon(lambda: len(said()) > n and said()[-1].startswith(f"beat {bpm:.3f}")), said()[-3:])
        ok("and the sound is the same", playing() == sounds[1], (sounds, playing()))
        n = len(said())
        desk.key("Escape")
        ok("Escape closes the page", soon(lambda: "metronome |" not in m.at()), m.at())
        foot(2, 1)
        ok("and SW1 is the owner's sound again", soon(lambda: playing() == sounds[0]) and len(said()) == n, (playing(), said()[n:]))
        desk.click(window.BAR["Learn"], 18)
        time.sleep(1.0)
        desk.picture("alone-learn")
        desk.click(190, 331)  # Options
        time.sleep(0.6)
        desk.mouse.stdin.write("wheel 600 520 2000\n")
        desk.mouse.stdin.flush()
        desk.mouse.stdout.readline()
        time.sleep(4.0)  # and the message has gone
        desk.picture("alone-options")
        desk.click(*METRONOME)
        time.sleep(1.0)
        desk.picture("alone-again")
        foot(2, 4)
        ok("open again, the button is off", soon(lambda: "metronome |" in m.at() and playing() == sounds[1]) and len(said()) == n, (m.at(), said()[n:]))
        # ---- a record takes the beat over
        press = lambda: (c.client.event_output(window.ProgramChangeEvent(channel=15, value=10 * LEARN), port=c.port), c.client.drain_output())
        press()  # the pedal's Learn bank, SW1: play
        ok("the record has the beat: its own stops, then the record's clicks come", soon(lambda: "stop" in said() and any(x.startswith("hit") for x in said()[said().index("stop"):]), 9.0), (said()[-4:], m.at()))
        time.sleep(2.5)
        last = said()[said().index("stop") + 1:]
        ok("and its own are silent from there", last and not any(x.startswith("beat") for x in last), last[:6])
        press()
        ok("the record over, its own begin again, once", soon(lambda: said()[-1].startswith("beat")) and said()[-2] == "clear" and said()[-1].split()[1] == f"{bpm:.3f}", said()[-4:])
        m.p.terminate()
        ok("it ends", m.ends(12) == 0)
        ok("and the click's process with it", soon(gone))
        time.sleep(0.5)
        ok("nothing is left", not window.left(c), window.left(c))
    finally:
        c.close()


def one(desk):
    c = life.Case("one")
    window.plug(c)
    ears = None
    try:
        world(c.dir)
        find = lambda what: [x for d in (c.dir, window.RUN) for x in d.rglob(what)]
        ears = gig_world.Ears(c.dir / "judge.sock", [], lambda: next(iter(find("fcb-practice.sock") + find("fcb-gig-*.sock"))))

        def playing():
            """The players that roll, by the page they belong to."""
            out = []
            for f in find("fcb-practice.sock") + find("fcb-gig-*.sock"):
                try:
                    p = gig_world.Mpv(f)
                    if p.get("pause") is False and p.get("time-pos") is not None:
                        out.append(f.name.split("-")[1].split(".")[0])
                except (OSError, ValueError):
                    pass
            return out

        def soon(good, limit=8.0):
            end = time.monotonic() + limit
            while time.monotonic() < end:
                if good():
                    return True
                time.sleep(0.05)
            return False
        most = []

        def watch(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                most.append(playing())
                time.sleep(0.05)
        m = Mood(desk, "one", "look=forge", "made-up=0", "open=learn-stage", case=c)
        ok("the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        (c.dir / "state.json").write_text(json.dumps(json.loads((c.dir / "state.json").read_text()) | {"ears": str(c.dir / "judge.sock")}))
        time.sleep(1.0)
        desk.key("p")
        ok("Practice plays", soon(lambda: playing() == ["practice"]), m.at())
        desk.click(window.BAR["Gig"], 18)
        ok("Gig opens over it", m.until("at gig |"), m.at())
        time.sleep(1.5)
        desk.key("Return")
        ok("a song in Gig plays", soon(lambda: "gig" in playing(), 12.0), (playing(), m.at()))
        watch(1.0)
        ok("and Practice doesn't", playing() == ["gig"], playing())
        desk.picture("one-gig")
        desk.key("space")
        ok("Gig waits", soon(lambda: "gig" not in playing()), playing())
        desk.click(window.BAR["Learn"], 18)
        m.until("at learn |")
        time.sleep(1.0)
        c.client.event_output(window.ProgramChangeEvent(channel=15, value=10 * LEARN), port=c.port)
        c.client.drain_output()
        ok("the pedal's SW1 is still Gig's, whose song goes on", soon(lambda: playing() == ["gig"]), (playing(), m.at()))
        desk.key("p")
        ok("P plays Practice again", soon(lambda: "practice" in playing()), (playing(), m.at()))
        watch(1.0)
        ok("and Gig waits", playing() == ["practice"], playing())
        ok("and never two at once", max(len(x) for x in most) == 1, [x for x in most if len(x) > 1][:3])
        m.p.terminate()
        ok("it ends", m.ends(12) == 0)
        time.sleep(0.5)
        ok("nothing is left", not window.left(c), window.left(c))
    finally:
        if ears:
            ears.close()
        c.close()


LEARN = 9  # the bank with Practice's switches
METRONOME = (161, 592)
PEDAL_BUTTON = (770, 530)


def main():
    if window.MODE in (["pedal"], ["alone"], ["one"]):
        was = window.session()
        with Desk() as desk:
            {"pedal": pedal, "alone": alone, "one": one}[window.MODE[0]](desk)
        ok("the user session's environment is as it was", window.session() == was)
        print(f"{window.checks} checks, {len(window.wrong)} wrong")
        return 1 if window.wrong else 0
    was = window.session()
    with Desk() as desk:
        c = life.Case("learn")
        window.plug(c)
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
            (c.dir / "hush").touch()
            time.sleep(0.3)
            ok("the guitar's recorder still runs, silent", any("sleep 600" in x for x in window.left(c)), window.left(c))
            m.p.terminate()
            m.ends(12)
            c.gone(1)
            ok("closed while it plays: the recorder ends too", not c.wrong, c.wrong)
            (c.dir / "hush").unlink()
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
