"""Golden data for blood/learning's player: what practice.py's Practice starts for made-up Sections, states, grids and
stems, down to mpv's arguments; what it says over mpv's socket; and how it reads mpv's and ffmpeg's answers. No process
starts. The sound itself is check_play.py's.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_player.py [--check]
"""
import json
import random
import re
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[2] / "guitarmood/src")]
import practice  # noqa: E402
import practice_coach as pc  # noqa: E402

LINES = []


class Socket:
    def __init__(self, *a):
        pass

    def connect(self, path):
        pass

    def makefile(self, mode):
        return self

    def write(self, line):
        LINES.append(line.decode())

    def flush(self):
        pass

    def readline(self):
        return REPLIES.pop(0) if REPLIES else b'{"error": "success", "data": null}\n'


REPLIES = []


def start(r, k):
    argv = []
    proc = types.SimpleNamespace(poll=lambda: None, wait=lambda t: 0)
    practice.subprocess = types.SimpleNamespace(Popen=lambda a, **k: (argv.append([a, k["env"].get("PIPEWIRE_QUANTUM")]), proc)[1], PIPE=0, DEVNULL=0)
    practice.socket = types.SimpleNamespace(socket=Socket, AF_UNIX=0)
    backing = r.choice((None, "/b/no-guitar.flac", "/b/no-guitar-no-vocals.flac"))
    cue = round(r.uniform(0, 5), 3)
    s = {"name": "Riff", "record": "/r/The song.flac", "cue": cue, "end": round(cue + r.uniform(6, 14), 3)}
    if r.random() < .8:
        s["first_note"] = round(cue + r.uniform(0, 1.5), 3)
    if backing:
        s["backing_record"] = backing
    period, t, beats = r.uniform(.4, .7), .3, []
    while t < 21:
        beats.append(round(t, 3))
        t += period
    grid = None if r.random() < .15 else {"beats": beats, "downbeats": beats[r.randrange(4)::4], "steady": r.random() < .8, "stem_lag": .0213}
    if grid and r.random() < .1:
        del grid["steady"]
    key = practice.section_key(s)
    st = {"hear": r.choice(("song", "backing", "backing", "backing")), "click": r.choice(("off", "count-in", "on", "on", "loud")), "guide": r.choice((0, 0, 25, 100)), "hear_first": r.random() < .3,
          "gains": {practice.section_key({**s, "record": x}): r.choice((-3.2, 0.0, 4.5)) for x in (s["record"], backing) if x}}
    if r.random() < .5:
        i = r.randrange(0, 5)
        st["loops"] = {key: [i, i + r.randrange(0, 3)]}
    if r.random() < .5:
        st["mixes"] = {key: {p: r.choice((0, 40, 100)) for p in practice.MIX_PARTS if r.random() < .7}}
    have = [p for p in practice.MIX_STEMS if r.random() < .8]
    speed, outside = r.choice((1.0, .85, .5)), r.random() < .3
    made, said, wanted = [], [], []
    practice.mix_stems = lambda s: {p: Path(f"/stems/{p}.flac") for p in have}
    practice.guide_stem = lambda s: Path("/stems/guitar.flac") if "guitar" in have else None
    practice.click_track = lambda g, a, b, path, mode, sr, shift: made.append({"path": str(path), "cue": a, "first": g["first_note"], "end": b, "count_in_only": mode == "count-in", "rate": sr, "shift": shift})
    practice.sample_rate = lambda p: 44100 if "song" in p else 48000
    pc.cached_grid = lambda s, d: grid
    p = practice.Practice.__new__(practice.Practice)
    p.__dict__.update(on=True, section=s, player=None, passes=None, now=None, ao=None, link=lambda: None, player_cls=practice.Mpv, notify=said.append, grids_dir=Path("/g"), clicks_dir=Path("/clicks"), outside_click=outside,
                      _rates={}, _turn=None)
    p._state, p._stop, p._listen, p._fetch_grid = (lambda: st), (lambda: None), (lambda speed: None), (lambda s: wanted.append(1))
    Path_mkdir, practice.Path.mkdir = practice.Path.mkdir, lambda self, **k: None
    try:
        p._start(s, speed)
    finally:
        practice.Path.mkdir = Path_mkdir
    args = argv[0][0][1:]
    turn = p._turn
    level = p.guide_level()
    del LINES[:]
    out = {"section": json.dumps(s), "state": json.dumps(st), "grid": json.dumps(grid), "stems": [f"/stems/{x}.flac" for x in have], "metronome": outside, "speed": speed, "gain": st["gains"][practice.section_key({**s, "record": p._playing(s)[0]})],
           "rate": practice.sample_rate(p._playing(s)[0]), "args": args[:4] + args[5:], "quantum": argv[0][1], "click": made[0] if made else None, "first": p.now["first"], "turn": turn, "find": bool(wanted), "say": said[-1] if said else None,
           "called": p._playing(s)[1]}
    # then the mix and the guide change while it plays
    st2 = {**st, "mixes": {key: {q: r.choice((0, 40, 70, 100)) for q in practice.MIX_PARTS}}}
    p._state = lambda: st2
    stems, main = p._mix_inputs(s, p._playing(s)[0])
    guide = r.choice((None, .25, 1.0))
    took = p.player.set_mix(guide, stems, main)
    p.player.set_guide(.5)
    p.player.set_speed(.65)
    p.player.play()
    p.player.position()
    out["later"] = {"state": json.dumps(st2), "guide": guide, "took": took, "lines": [x for x in LINES]}
    if turn:
        words = []
        p.notify = words.append
        p._state = lambda: st
        p.player.set_guide = lambda x: words.append(x)
        for _ in range(2):
            p._turn_wrap()
        out["turns"] = {"level": level, "words": [words[1], words[3]], "levels": [words[0], words[2]]}
    return out


def answers():
    out = []
    m = practice.Mpv.__new__(practice.Mpv)
    m._conn = Socket()
    m._cmd_lock = practice.threading.Lock()
    for lines in (['{"event": "seek"}', '{"data": 12.5, "error": "success"}'], ['{"error": "property unavailable"}'], ['{"request_id": 0}'], ['{"error": "success"}']):
        REPLIES[:] = [(x + "\n").encode() for x in lines]
        try:
            got = json.dumps(m.command("get_property", "time-pos"))
        except RuntimeError as e:
            got = str(e)
        out.append({"lines": lines, "want": got})
    return out


def measured():
    """ffmpeg's loudness report, as `measure` reads it."""
    out = []
    for i, p in (("-14.2", "-0.8"), ("-23.0", "-9.1"), ("-inf", "-inf"), ("-70.0", "-inf"), (None, None), ("-9.9", "0.5")):
        text = "[Parsed_ebur128_0 @ 0x1] t: 3 I: -99.0 LUFS\n" + (f"  Integrated loudness:\n    I:         {i} LUFS\n    Threshold: -24.6 LUFS\n\n  True peak:\n    Peak:       {p} dBFS\n" if i else "")
        practice.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stderr=text))
        try:
            got = practice.gain_for(*practice.measure("/x", 1.0, 2.0))
        except practice.SectionError:
            got = None
        out.append({"text": text, "want": got})
    return out


def build():
    real_rate = practice.sample_rate
    rates = []
    for text in ("44100\n", "0\n", "", "N/A", "48000\n", "7999", "96000"):
        practice.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=text))
        rates.append({"text": text, "want": real_rate("/x")})
    r = random.Random(4)
    data = {"rates": rates, "measured": measured(), "answers": answers(), "ports": [[x, re.escape(x)] for x in ("Scarlett 2i2 USB", "a.b+c (Pro) #1 ~$^\\", "x_y/z,é")]}
    import qtractor_rig
    data["output"], data["quantum"] = qtractor_rig.OUTPUT, qtractor_rig.QUANTUM
    data["starts"] = [start(r, k) for k in range(120)]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "player.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "player.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made.encode())} bytes")
    from collections import Counter
    g = json.loads(made)["starts"]
    print(Counter(x["say"] for x in g), Counter(bool(x["click"]) for x in g), Counter(x["turn"] for x in g), Counter(x["later"]["took"] for x in g), Counter(x["find"] for x in g))
