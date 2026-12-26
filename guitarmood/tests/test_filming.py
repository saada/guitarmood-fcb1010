"""FILM IT (filming.py, filming_bridge.py, experiments D76): the pre-flight's checks and their block/warn
rules, the 3-Take session from the pedal, the best Take kept by itself, nothing deleted before the
keeper's render succeeds, the bridge's filmIt slot and the phone. Fake players, transport, cameras,
tuner and scorer: no camera, no audio device and no rig is opened, nothing plays aloud."""

import json
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal
from test_practice import FakeAngle, FakePlayer, FakeTransport, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
from guitarmood import filming_bridge, remote

import filming  # noqa: E402
import practice  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402

SEVEN = "B E A D G B E".split()


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def qwait(qapp, cond, timeout=10):
    deadline = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < deadline, "timed out"
        qapp.processEvents()
        time.sleep(0.01)


def jpg(path, color="0x808080", w=270, h=480):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:d=1", "-frames:v", "1",
                    str(path)], check=True)
    return path


def wav(path, x, rate=48000):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def plucks(level, seconds=4.0, rate=48000):
    t = np.arange(int(seconds * rate)) / rate
    return level * np.sin(2 * np.pi * 110 * t) * np.exp(-(t % 0.5) / 0.1)


# ---------------------------------------------------------------- the checks, one by one
def test_the_section_must_fit_a_short():
    ok = filming.check_section({"name": "Solo", "cue": 300, "first_note": 304, "end": 346})
    assert ok["level"] == "ok" and "a 42 s Short" in ok["detail"]
    long_ = filming.check_section({"name": "Solo", "cue": 300, "first_note": 304, "end": 364})
    assert long_["level"] == "fail" and "60.0 s, over 59.5 s" in long_["detail"] and "STUDIO" in long_["fix"]
    short = filming.check_section({"name": "Riff", "cue": 10, "end": 30})
    assert short["level"] == "warn" and "20 s Short" in short["detail"]
    gone = filming.check_section(None, "the Record isn't there: /x.flac")
    assert gone["level"] == "fail" and gone["detail"] == "the Record isn't there: /x.flac"


def test_the_rig_must_be_live_with_no_take_waiting():
    assert filming.check_rig(False)["level"] == "fail"
    assert filming.check_rig(True, {"n": 3, "state": "pending"})["level"] == "fail"
    assert "SW4 keeps it" in filming.check_rig(True, {"n": 3, "state": "pending"})["fix"]
    assert filming.check_rig(True, {"n": 3, "state": "recording"})["level"] == "fail"
    plan = filming.check_rig(True, None, plan_running=True)
    assert plan["level"] == "warn" and "FILM IT stops it" in plan["detail"]
    assert filming.check_rig(True)["level"] == "ok"


def test_a_camera_must_answer_and_dim_or_moved_only_warns():
    phone = {"name": "fretboard", "kind": "srt", "port": 9001}
    brio = {"name": "wide", "kind": "v4l2", "device": "/dev/v4l/by-id/x"}
    gone = filming.check_camera(phone, {"ok": False, "why": "no picture yet: is the phone streaming?"})
    assert gone["level"] == "fail" and "Moblin" in gone["fix"] and "9001" in gone["fix"] and gone["id"] == "camera:fretboard"
    unplugged = filming.check_camera(brio, {"ok": False, "why": "not plugged in"})
    assert unplugged["level"] == "fail" and "Plug it in" in unplugged["fix"]
    assert "Close what's using it" in filming.check_camera(brio, {"ok": False, "why": "busy (recording a Take?)"})["fix"]
    flat = [128] * (filming.GRAY_W * filming.GRAY_H)
    dim = filming.check_camera(brio, {"ok": True, "thumb": "/t.jpg", "luma": 30.0, "gray": [30] * len(flat)})
    assert dim["level"] == "warn" and "dim (brightness 30 of 255)" in dim["detail"] and "light" in dim["fix"]
    half = [40] * (len(flat) // 2) + [220] * (len(flat) // 2)
    moved = filming.check_camera(brio, {"ok": True, "thumb": "/t.jpg", "luma": 130.0, "gray": half}, ref=half[::-1])
    assert moved["level"] == "warn" and "framing changed since the last keeper" in moved["detail"]
    fine = filming.check_camera(brio, {"ok": True, "thumb": "/t.jpg", "luma": 130.0, "gray": half}, ref=half)
    assert fine["level"] == "ok" and "framed as the last keeper" in fine["detail"] and fine["thumb"] == "/t.jpg"
    none = filming.check_no_cameras()
    assert none["level"] == "fail" and "Cameras" in none["fix"]


def test_framing_change_ignores_the_light_but_not_a_move():
    a = [40] * 200 + [220] * 376
    assert filming.framing_change(a, a) == 0
    assert filming.framing_change(a, [x + 30 for x in a]) == pytest.approx(0, abs=1e-9)  # a lamp on: levelled away
    assert filming.framing_change(a, a[::-1]) > filming.FRAMING_WARN
    assert filming.framing_change(a, None) is None and filming.framing_change(a, a[:10]) is None


def test_the_disk_must_hold_three_takes_and_the_render():
    specs = [{"kind": "srt"}, {"kind": "srt"}, {"kind": "v4l2"}]
    need = filming.disk_needed_gb(45, specs)
    # 48 s a Take: (0.96 + 1.6 + 1.6 + 4.0) MB/s x 3 Takes + the keeper's video again + 300 MB, + 2 GB to spare
    assert need == pytest.approx((3 * 48 * 8.16 + 48 * 7.2 + 300) / 1000 + 2.0)
    assert filming.disk_needed_gb(45, []) < need
    assert filming.check_disk((need - 0.1) * 1e9, 45, specs)["level"] == "fail"
    assert filming.check_disk((need + 1) * 1e9, 45, specs)["level"] == "warn"
    ok = filming.check_disk(100e9, 45, specs)
    assert ok["level"] == "ok" and ok["detail"].startswith("100.0 GB free")


def test_recent_dropouts_warn_and_old_ones_dont():
    now = 1_000_000.0
    assert filming.check_drops([], now)["level"] == "ok"
    old = [{"t": now - 3600, "kind": "drop", "count": 5}]
    assert filming.check_drops(old, now)["level"] == "ok"
    recent = [{"t": now - 120, "kind": "drop", "count": 3}, {"t": now - 30, "kind": "silence"},
              {"t": now - 10, "kind": "graph"}]  # a graph change isn't a drop
    w = filming.check_drops(recent, now)
    assert w["level"] == "warn" and w["detail"].startswith("4 dropout / silences in the last 10 min (the last 30 s ago)")
    assert filming.check_drops([], now, load_pct=85)["level"] == "warn"


def test_tuning_folds_the_tuners_readings_and_blocks_only_when_far_off():
    acc = {}
    for c in (12.0, 11.0, 13.0, 40.0):  # the low B, a 40-cent attack among them
        filming.fold_tuning(acc, {"live": True, "pitched": True, "string": 0, "stringCents": c})
    filming.fold_tuning(acc, {"live": False, "pitched": True, "string": 1, "stringCents": 0})  # held, not live
    filming.fold_tuning(acc, {"live": True, "pitched": True, "string": -1, "stringCents": None})  # no string near
    filming.fold_tuning(acc, {"live": True, "pitched": False})
    assert set(acc) == {0} and filming.tuning_readings(acc) == {0: 13.0}
    assert filming.check_tuning({}, SEVEN)["level"] == "warn"
    assert "Listening" in filming.check_tuning({}, SEVEN, listening=True)["detail"]
    off = filming.check_tuning({0: 13.0, 1: 1.0}, SEVEN)
    assert off["level"] == "fail" and off["detail"] == "The low B +13 cents off (over ±10)" and "SW10" in off["fix"]
    assert filming.check_tuning({i: 7.0 if i == 3 else 0.5 for i in range(7)}, SEVEN)["level"] == "warn"
    partial = filming.check_tuning({0: 1.0, 1: -2.0}, SEVEN)
    assert partial["level"] == "warn" and "2 of 7 strings" in partial["detail"] and "E (7)" in partial["detail"]
    ok = filming.check_tuning({i: (-1) ** i * 2.0 for i in range(7)}, SEVEN)
    assert ok["level"] == "ok" and ok["detail"].startswith("All 7 strings within ±5 cents")
    assert [s["cents"] for s in ok["strings"]] == [2.0, -2.0, 2.0, -2.0, 2.0, -2.0, 2.0]


def test_the_input_level_comes_from_a_recent_pass_or_the_strums(tmp_path):
    shorts = tmp_path / "shorts"
    normal = wav(shorts / "passes" / "solo" / "20261211-200000.wav", plucks(0.4))
    st = filming.di_stats(normal)
    assert st["clipped"] == 0 and -9 < st["peak_db"] < -7 and st["seconds"] == 4.0
    assert filming.check_di({**st, "age_s": 600})["level"] == "ok"
    clipped = filming.di_stats(wav(tmp_path / "hot.wav", plucks(1.6)))
    c = filming.check_di({**clipped, "age_s": 60})
    assert c["level"] == "warn" and c["detail"].startswith("Clipping") and "gain down" in c["fix"]
    quiet = filming.di_stats(wav(tmp_path / "quiet.wav", plucks(0.004)))
    assert filming.check_di({**quiet, "age_s": 60})["level"] == "warn"
    assert filming.check_di(None, strum_db=-52.0)["level"] == "warn"
    assert filming.check_di(None, strum_db=-18.0)["level"] == "ok"
    assert filming.check_di(None, None)["level"] == "ok"  # not measured is no reason to stop
    got = filming.recent_pass(shorts / "section.json")
    assert got is not None and got[0] == normal and got[1] < 60
    assert filming.recent_pass(shorts / "section.json", now=time.time() + 4 * 3600) is None  # too old to say


def test_the_phone_remote_is_information_only():
    assert filming.check_remote(None)["level"] == "ok" and "SHORTS → PHONE" in filming.check_remote(None)["detail"]
    assert filming.check_remote({"on": True, "clients": 2})["detail"] == "On · 2 phones connected"


def test_start_needs_no_fail_and_warnings_let_it_through():
    ok, warn, fail = (filming.check("a", "A", lv, "") for lv in ("ok", "warn", "fail"))
    assert filming.verdict([ok, warn])["can_start"] and filming.verdict([ok, warn])["line"] == "Ready · 1 warning"
    v = filming.verdict([ok, warn, fail])
    assert not v["can_start"] and v["worst"] == "fail" and v["line"] == "1 to fix before filming"


def test_a_snapshot_is_read_for_brightness(tmp_path):
    def shoot(color):
        return lambda spec, out: (jpg(Path(out), color) and (True, ""))
    lit = filming.snapshot({"name": "wide"}, tmp_path / "lit.jpg", shoot("0xB0B0B0"))
    dark = filming.snapshot({"name": "wide"}, tmp_path / "dark.jpg", shoot("0x181818"))
    assert lit["ok"] and lit["luma"] > 150 and len(lit["gray"]) == filming.GRAY_W * filming.GRAY_H
    assert dark["luma"] < filming.DIM_LUMA
    gone = filming.snapshot({"name": "wide"}, tmp_path / "x.jpg", lambda spec, out: (False, "not plugged in"))
    assert gone == {"ok": False, "why": "not plugged in", "thumb": "", "gray": None, "luma": None}


# ---------------------------------------------------------------- the best Take
def take(n, score, clean=False, within=0.8, abs_ms=10.0, state="done", dropped=()):
    return {"n": n, "state": state, "score": score, "clean": clean, "dropped": list(dropped),
            "timing": {"within_25ms": within, "abs_ms": abs_ms}}


def test_the_best_take_is_whole_then_clean_then_score_then_timing():
    assert filming.best_take([take(1, 64), take(2, 80), take(3, 71)])["n"] == 2
    assert filming.best_take([take(1, 64), take(2, 80), take(3, 71, clean=True)])["n"] == 3  # clean preferred
    assert filming.best_take([take(1, 90, state="stopped"), take(2, 50)])["n"] == 2  # a stopped Take is never the keeper
    assert filming.best_take([take(1, 70, within=0.8), take(2, 70, within=0.9)])["n"] == 2  # a tie: timing
    assert filming.best_take([take(1, 70, abs_ms=9.0), take(2, 70, abs_ms=14.0)])["n"] == 1
    assert filming.best_take([take(1, 88, clean=True, dropped=["wide"]), take(2, 60)])["n"] == 2  # every Angle first
    assert filming.best_take([take(1, None), take(2, None)])["n"] == 2  # unscored: the later one
    assert filming.best_take([take(1, 90, state="stopped"), take(2, 80, state="discarded")]) is None
    assert filming.take_words(take(2, 71.4, clean=True)) == "take 2 (score 71, clean)"


# ---------------------------------------------------------------- the session, from the pedal
class Scorer:
    """Practice's scorer: each Take's result in turn, and whether a Take was recording when it ran."""

    def __init__(self, results):
        self.results, self.calls, self.during = list(results), [], []
        self.p = None

    def __call__(self, wav_path, s, speed, latency_ms=None, hint_ms=None):
        self.calls.append((Path(wav_path).name, speed, s["cue"], s["end"]))
        self.during.append(self.p.recording() if self.p is not None else None)
        return self.results.pop(0)


def scored(score, clean=False, within=0.8):
    return {"score": score, "clean": clean, "timing": {"within_25ms": within, "abs_ms": 12.0}, "hit": 40, "expected": 42,
            "extra": 3, "pitch_ok": 0.8, "bars": []}


@pytest.fixture
def film(section, monkeypatch):
    """The Section in the library (FILM IT films library Sections) and a short pause between Takes."""
    monkeypatch.setattr(practice, "SECTION", section)
    monkeypatch.setattr(filming, "PAUSE_S", 0.3)
    s = json.loads(section.read_text())
    lib = practice.library_dir(section)
    lib.mkdir(exist_ok=True)
    (lib / "solo.json").write_text(json.dumps({**s, "order": 1}))
    practice.select("solo", section)
    return "solo"


def recording(p, after=None):
    """Wait for a FILM IT Take to be recording (its player made), other than `after`. -> the Take."""
    wait_for(lambda: p.take is not None and p.take is not after and p.take["state"] == "recording" and "since" in p.take)
    return p.take


def play_through(p, after=None):
    """The song reaches the Section's end. -> the Take."""
    t = recording(p, after)
    player = FakePlayer.made[-1]
    assert not player.loop and player.args[3] == 1.0  # once, at 100 %
    player.ended = True
    wait_for(lambda: p.take is not t)
    return t


def test_three_takes_back_to_back_keep_the_best_and_queue_its_render(section, film):
    notes = []
    sc = Scorer([scored(64), scored(71, clean=True), scored(80)])
    p = make(section, notify=notes.append, scorer=sc, angles=[FakeAngle("wide")])
    sc.p = p
    p._remember_value("click", "on")
    p._remember_value("trainer", True)
    assert p.press("film", "arm:solo") == "FILM IT armed · As I Am solo · SW1 in bank 8 starts 3 Takes (or START)"
    assert p.press("faster") == "Practice is off: SW1 starts it"  # armed: the other switches are as ever
    assert p.press("record") == "FILM IT · As I Am solo · 3 Takes at 100 %"  # SW4 starts it
    t1 = play_through(p)
    assert (p.click_mode(), p.trainer_on()) == ("count-in", False)  # count-in on, trainer off while filming
    assert p._saved()[practice.section_key(practice.load_section(section))] == 1.0
    assert p.press("slower") == "FILM IT is filming As I Am solo: SW1 stops it"
    assert p.press("stop") == "FILM IT is filming As I Am solo: SW1 stops it"  # the studio's stop never ends it
    t2 = play_through(p, t1)
    play_through(p, t2)
    wait_for(lambda: p.film.state == "done", timeout=10)
    st = p.film.status()
    assert [(t["n"], t["state"], t["score"]) for t in st["takes"]] == [(1, "done", 64), (2, "done", 71), (3, "done", 80)]
    assert sc.during == [False, False, False]  # scored between Takes, never during one (D66)
    assert [c[1:] for c in sc.calls] == [(1.0, 321.0, 368.0)] * 3 and all(c[0].endswith(".wav") for c in sc.calls)
    keeper = Path(st["keeper"]["dir"])
    assert st["keeper"]["n"] == 2  # clean beats a higher score
    assert (keeper.parent / "keeper").resolve() == keeper.resolve()
    assert json.loads((keeper / "take.json").read_text())["keeper"] is True
    assert json.loads((keeper / "take.json").read_text())["film"]["score"] == 71
    job = studio.job(render.job_id(keeper))
    assert job["kind"] == "render" and job["state"] == "waiting" and job["take"] == str(keeper)
    assert all(Path(t["dir"]).is_dir() for t in st["takes"])  # nothing deleted before the render
    rec = json.loads(next(filming.sessions_dir(section).glob("*.json")).read_text())
    assert rec["state"] == "rendering" and rec["keeper"] == str(keeper) and len(rec["others"]) == 2
    log = [json.loads(x) for x in section.with_name("practice-log.jsonl").read_text().splitlines()]
    assert [(e["speed"], e["score"], e["section"]) for e in log] == [(1.0, 64, "solo"), (1.0, 71, "solo"), (1.0, 80, "solo")]
    assert "Kept take 2 (score 71, clean) · rendering" in notes
    assert "Take 2 of 3 in 0 s · SW4 now · SW1 stops" in notes or any(n.startswith("Take 2 of 3 in") for n in notes)
    assert (p.click_mode(), p.trainer_on()) == ("on", True)  # put back
    assert p.press("faster").startswith("Practice is off")  # done: the switches are Practice's again
    p.close()


def test_sw1_stops_and_keeps_the_best_whole_take_so_far(section, film):
    p = make(section, scorer=Scorer([scored(60)]))
    p.press("film", "start:solo")
    t1 = play_through(p)
    recording(p, t1)
    assert p.press("practice") == "FILM IT stopping: the best whole Take so far is kept"
    wait_for(lambda: p.film.state == "done", timeout=10)
    st = p.film.status()
    assert [(t["n"], t["state"]) for t in st["takes"]] == [(1, "done"), (2, "stopped")]
    assert st["keeper"]["n"] == 1
    assert Path(st["takes"][1]["dir"]).is_dir()  # stopped mid-way: kept on disk, not the keeper
    p.close()


def test_no_whole_take_keeps_nothing_and_deletes_nothing(section, film):
    notes = []
    p = make(section, notify=notes.append, scorer=Scorer([]))
    p.press("film", "start:solo")
    t = recording(p)
    p.press("film", "stop")  # the phone's or the panel's STOP
    wait_for(lambda: p.film.state == "stopped", timeout=10)
    assert p.film.keeper is None and Path(t["dir"]).is_dir()
    assert json.loads((Path(t["dir"]) / "take.json").read_text())["keeper"] is False
    assert not (Path(t["dir"]).parent / "keeper").exists()
    assert "FILM IT stopped: no whole Take, nothing kept (1 in TAKES, undecided)" in notes
    p.close()


def test_sw5_discards_a_take_and_it_goes_again(section, film, monkeypatch):
    monkeypatch.setattr(filming, "PAUSE_S", 30.0)
    p = make(section, scorer=Scorer([scored(50), scored(55)]))
    p.press("film", "start:solo")
    t = recording(p)
    assert p.press("discard") == "Take 1 stopped · discarded"
    wait_for(lambda: not Path(t["dir"]).exists())
    wait_for(lambda: p.film.state == "between", timeout=10)  # the pause, then Take 1 again
    assert p.press("record") == "Next Take: now"
    again = play_through(p, t)
    wait_for(lambda: p.film.state == "between", timeout=10)
    assert p.press("discard") == "Take 1 discarded · it goes again"  # between Takes: the one just recorded
    assert not Path(again["dir"]).exists()
    assert p.press("record") == "Next Take: now"  # SW4 between Takes: no waiting out the pause
    recording(p, again)
    st = p.film.status()
    assert [(x["n"], x["state"]) for x in st["takes"]] == [(1, "discarded"), (1, "discarded"), (1, "recording")]
    assert st["n"] == 1 and st["of"] == 3
    p.press("practice")
    wait_for(lambda: p.film.state in ("stopped", "done"), timeout=10)
    p.close()


def test_a_take_that_cannot_record_stops_the_session(section, film):
    notes = []
    p = make(section, notify=notes.append, transport=FakeTransport(section.parent, fail=True))
    p.press("film", "start:solo")
    wait_for(lambda: p.film.state in ("failed", "stopped"), timeout=10)
    assert p.film.keeper is None and any("didn't record" in n or "didn't start" in n for n in notes)
    p.close()


def test_film_presses_say_what_they_did(section, film):
    notes = []
    p = make(section, notify=notes.append)
    assert p.press("film", "next") == "FILM IT isn't filming"
    assert p.press("film", "disarm") == ""
    p.press("film", "arm:solo")
    assert p.film.state == "armed" and p.press("film", "disarm") == "FILM IT disarmed" and p.film is None
    assert p.press("film", "start:nope").startswith("FILM IT · ")
    wait_for(lambda: p.film.state == "failed")  # no such Section: it says so, nothing recorded
    assert any(n.startswith("FILM IT stopped: ") for n in notes) and p.take is None
    assert p.press("film", "start:solo").startswith("FILM IT · ")  # a failed session makes way for a new one
    recording(p)
    p.press("film", "stop")
    wait_for(lambda: p.film.state == "stopped", timeout=10)
    p.close()


# ---------------------------------------------------------------- the other Takes: the trash, once the keeper's Short passed (D140)
def trashed():
    d = Path(os.environ["GUITARMOOD_TRASH"]) / "Trash/files"
    return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


def passed(k, ok=True, **more):
    """The keeper's Short is there, with its check's verdict."""
    (k / "short.mp4").write_bytes(b"mp4")
    qc.write(k, {"ok": ok, "rule": qc.RULE, "problems": [] if ok else ["The loop bumps"], **more})


def a_take(name, keeper=False):
    d = practice.SECTION.with_name("takes") / "solo" / name
    d.mkdir(parents=True)
    (d / "take.json").write_text(json.dumps({"take": 1, "section": {"name": "Solo", "id": "solo"}, "keeper": keeper}))
    return d


def a_session(keeper, others):
    d = filming.sessions_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "20261211T200000.json").write_text(json.dumps({"v": 1, "started": "2026-12-11T20:00:00", "state": "rendering",
                                                         "section": "solo", "keeper": str(keeper),
                                                         "others": [str(o) for o in others],
                                                         "takes": [{"n": 1, "dir": str(keeper), "score": 96.0}]}))
    return d / "20261211T200000.json"


def test_the_other_takes_go_only_once_the_keepers_short_has_rendered():
    k, o1, o2 = a_take("20261211-200001", keeper=True), a_take("20261211-200101"), a_take("20261211-200201")
    rec = a_session(k, [o1, o2])
    studio._write_job(render.job_id(k), id=render.job_id(k), kind="render", state="running", progress=0.4)
    assert filming.settle() == [] and o1.is_dir() and o2.is_dir()  # rendering
    studio._write_job(render.job_id(k), state="failed", error="boom")
    assert filming.settle() == [] and o1.is_dir()  # failed: everything stays
    passed(k)
    studio._write_job(render.job_id(k), state="running")  # a render again, its old short still there
    assert filming.settle() == [] and o1.is_dir()
    studio._write_job(render.job_id(k), state="done")
    o2_info = json.loads((o2 / "take.json").read_text())
    (o2 / "take.json").write_text(json.dumps({**o2_info, "keeper": True}))  # kept by hand meanwhile
    assert filming.settle() == [str(o1)]
    assert not o1.exists() and o2.is_dir() and k.is_dir()
    assert trashed() == [o1.name]  # in the trash, whole, with the way back
    assert (Path(os.environ["GUITARMOOD_TRASH"]) / "Trash/files" / o1.name / "take.json").is_file()
    assert f"Path={o1}" in (Path(os.environ["GUITARMOOD_TRASH"]) / f"Trash/info/{o1.name}.trashinfo").read_text()
    assert json.loads(rec.read_text())["state"] == "settled"
    assert filming.settle() == []  # settled once


def test_a_keeper_deleted_by_hand_leaves_the_rest():
    k, o = a_take("20261211-200001", keeper=True), a_take("20261211-200101")
    rec = a_session(k, [o])
    render.delete(k)
    assert filming.settle() == [] and o.is_dir() and json.loads(rec.read_text())["state"] == "abandoned"


@pytest.mark.parametrize("verdict", ["none", "failed", "stale", "broken"])
def test_the_other_takes_stay_until_the_short_has_passed_its_check(verdict):
    k, o = a_take("20261211-200001", keeper=True), a_take("20261211-200101")
    rec = a_session(k, [o])
    passed(k, ok=verdict != "failed", **({"rule": -1} if verdict == "stale" else {}))
    if verdict == "none":
        (k / "qc.json").unlink()
    if verdict == "broken":
        (k / "qc.json").write_text("{")
    said = []
    assert filming.settle(log=said.append) == [] and o.is_dir() and trashed() == []
    assert len(said) == 1 and "stay" in said[0]
    assert "the other Takes stay" in filming.last_status(max_age_s=1e12)["message"]
    assert filming.settle(log=said.append) == [] and len(said) == 1  # said once, not every 30 s
    passed(k)  # fixed: now they go
    assert filming.settle() == [str(o)] and trashed() == [o.name] and json.loads(rec.read_text())["state"] == "settled"
    assert "in the trash" in filming.last_status(max_age_s=1e12)["message"]


def a_tool(monkeypatch, tmp_path, name, script):
    d = tmp_path / "tools"
    d.mkdir(exist_ok=True)
    (d / name).write_text("#!/bin/sh\n" + script)
    (d / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(d))


@pytest.mark.parametrize("script", ["echo 'No space left on device' >&2; exit 1", "exit 0"])
def test_a_trash_that_cant_be_used_keeps_the_takes(monkeypatch, tmp_path, script):
    k, o1, o2 = a_take("20261211-200001", keeper=True), a_take("20261211-200101"), a_take("20261211-200201")
    a_session(k, [o1, o2])
    passed(k)
    path = os.environ["PATH"]
    a_tool(monkeypatch, tmp_path, "gio", script)  # it refuses, or says yes and does nothing
    said = []
    assert filming.settle(log=said.append) == [] and o1.is_dir() and o2.is_dir()
    assert len(said) == 1 and "trash" in said[0] and "stay" in said[0]
    monkeypatch.setenv("PATH", path)
    assert filming.settle() == [str(o1), str(o2)] and trashed() == [o1.name, o2.name]


def test_without_gio_the_trash_still_follows_the_desktops_rules(monkeypatch, tmp_path):
    k, o = a_take("20261211-200001", keeper=True), a_take("20261211-200101")
    a_session(k, [o])
    passed(k)
    t = Path(os.environ["GUITARMOOD_TRASH"]) / "Trash"
    (t / "files" / o.name).mkdir(parents=True)  # something with that name is in there already
    monkeypatch.setenv("PATH", str(tmp_path))
    assert filming.settle() == [str(o)] and trashed() == [o.name, f"{o.name}.2"]
    assert (t / f"files/{o.name}.2/take.json").is_file() and not o.exists()
    assert (t / f"info/{o.name}.2.trashinfo").read_text().startswith(f"[Trash Info]\nPath={o}\nDeletionDate=20")


def test_one_brought_back_from_the_trash_stays(monkeypatch, tmp_path):
    k, o1, o2 = a_take("20261211-200001", keeper=True), a_take("20261211-200101"), a_take("20261211-200201")
    a_session(k, [o1, o2])
    passed(k)
    path, real = os.environ["PATH"], shutil.which("gio")
    a_tool(monkeypatch, tmp_path, "gio", f'case "$*" in *200201) exit 1;; esac; exec {real} "$@"')
    assert filming.settle() == [str(o1)]
    (Path(os.environ["GUITARMOOD_TRASH"]) / "Trash/files" / o1.name).rename(o1)
    monkeypatch.setenv("PATH", path)
    assert filming.settle() == [str(o2)] and o1.is_dir()


SETTLE = "import sys; sys.path.insert(0, sys.argv[1]); import filming; print(len(filming.settle()))"


def whole(takes, trash):
    """Every Take is in exactly one place, with its files."""
    for d in takes:
        there = trash / "files" / d.name
        assert d.is_dir() != there.is_dir(), d.name
        at = d if d.is_dir() else there
        assert (at / "take.json").is_file() and (at / "rig.wav").stat().st_size == 100_000
        assert d.is_dir() or (trash / f"info/{d.name}.trashinfo").is_file()
    return sum(d.is_dir() for d in takes)


def test_killed_halfway_every_take_is_in_takes_or_in_the_trash():
    k = a_take("20261211-200001", keeper=True)
    others = [a_take(f"20261211-2101{i:02}") for i in range(30)]
    for d in others:
        (d / "rig.wav").write_bytes(b"x" * 100_000)
    a_session(k, others)
    passed(k)
    trash = Path(os.environ["GUITARMOOD_TRASH"]) / "Trash"
    argv = [sys.executable, "-c", SETTLE, str(Path(filming.__file__).parent)]
    for n in (1, 7, 19):
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL)
        wait_for(lambda: len(trashed()) >= n or p.poll() is not None, timeout=20)
        p.kill()
        p.wait()
        assert 0 < whole(others, trash) < 30
    assert subprocess.run(argv, capture_output=True, text=True, check=True).stdout.strip() != "0"
    assert whole(others, trash) == 0


@pytest.mark.skipif(subprocess.run(["unshare", "-rm", "true"], capture_output=True).returncode != 0, reason="no namespaces here")
def test_on_a_full_disk_no_take_is_lost(tmp_path):
    """A real full disk: a 4 MB one of its own, in a namespace."""
    r = subprocess.run(["unshare", "-rm", "sh", "-c", 'mount -t tmpfs -o size=4m none "$0" && exec "$@"', str(tmp_path),
                        sys.executable, str(Path(__file__).with_name("full_disk.py")), str(tmp_path), str(Path(filming.__file__).parent)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- the bridge: filmIt, the pre-flight, START
class FakeRouter:
    def __init__(self):
        self.injected = []
        self.practice = SimpleNamespace(take=None, film=None, _plan_running=lambda: False)

    def inject(self, item):
        self.injected.append(item)


class FakeTuner:
    made = []

    def __init__(self, on_reading, tuning=""):
        self.on_reading, self.tuning, self.stopped = on_reading, tuning, False
        FakeTuner.made.append(self)

    def start(self):
        return self

    def stop(self):
        self.stopped = True


def shorts_fixture(tmp_path, angles=("fretboard", "wide")):
    """Two Sections of one song in the library, the cameras' frames on disk, a recent pass."""
    rec = studio.RECORDS / "metropolis.flac"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_bytes(b"x")
    lib = practice.library_dir()
    lib.mkdir(parents=True, exist_ok=True)
    for k, (sid, name, cue) in enumerate((("metropolis-solo", "Solo", 300), ("metropolis-unison", "Unison", 400))):
        (lib / f"{sid}.json").write_text(json.dumps({"name": name, "record": str(rec), "cue": cue, "first_note": cue + 4,
                                                     "end": cue + 44, "order": k + 1}))
    practice.select("metropolis-solo")
    specs = [{"name": a, "kind": "srt", "port": 9001 + i} for i, a in enumerate(angles)]
    practice.SECTION.with_name("angles.json").write_text(json.dumps(specs))
    shots = tmp_path / "shots"
    for a in angles:
        jpg(shots / f"{a}.jpg", "0xA0A0A0")
    wav(practice.SECTION.with_name("passes") / "solo" / "20261211-200000.wav", plucks(0.3))
    return shots


def make_bridge(qapp, router, shots, **kw):
    FakeTuner.made = []
    fi = filming_bridge.FilmIt(router=lambda: router, tuning=lambda: SEVEN, shoot=filming_bridge.fixture_shoot(shots),
                               tuner_cls=FakeTuner, handoff_s=0.0, **kw)
    return fi


def checked(qapp, fi):
    qwait(qapp, lambda: fi.state["checks"] and not fi.state["checking"])
    return {c["id"]: c for c in fi.state["checks"]}


def test_film_it_opens_on_a_songs_sections_and_arms_once_nothing_fails(qapp, tmp_path):
    shots = shorts_fixture(tmp_path)
    router = FakeRouter()
    fi = make_bridge(qapp, router, shots)
    fi.filmIt("metropolis")  # the pipeline's slot (D75): a song id
    assert fi.state["open"] and fi.state["section"] == "metropolis-solo"
    assert [x["id"] for x in fi.state["sections"]] == ["metropolis-solo", "metropolis-unison"]
    cs = checked(qapp, fi)
    assert list(cs) == ["section", "rig", "camera:fretboard", "camera:wide", "disk", "drops", "tuning", "di", "remote"]
    assert cs["camera:fretboard"]["level"] == "ok" and cs["camera:fretboard"]["thumb"].startswith("file://")
    assert cs["tuning"]["level"] == "warn" and "Listening" in cs["tuning"]["detail"]  # its tuner listens
    assert cs["di"]["level"] == "ok" and "a pass" in cs["di"]["detail"]
    assert fi.state["verdict"]["can_start"]
    assert ("shorts", "film", "arm:metropolis-solo") in router.injected  # armed: SW4 starts it
    tuner = FakeTuner.made[-1]
    for _ in range(4):  # the low B, well flat: the tuning blocks
        tuner.on_reading({"live": True, "pitched": True, "string": 0, "stringCents": -14.0, "level_db": -20.0})
    qwait(qapp, lambda: not fi.state["verdict"]["can_start"])
    assert {c["id"]: c for c in fi.state["checks"]}["tuning"]["level"] == "fail"
    assert router.injected[-1] == ("shorts", "film", "disarm")
    fi.start()
    assert fi.state["message"] == "1 to fix first: each says how" and ("shorts", "film", "start:metropolis-solo") not in router.injected
    for i in range(7):  # retuned: every string in (the low B's last readings outvote its flat ones)
        for _ in range(6):
            tuner.on_reading({"live": True, "pitched": True, "string": i, "stringCents": 1.0, "level_db": -20.0})
    qwait(qapp, lambda: fi.state["verdict"]["can_start"])
    assert tuner.stopped  # every string heard: no capture left running
    fi.start()
    assert router.injected[-1] == ("shorts", "film", "start:metropolis-solo") and fi.state["view"] == "session"
    fi.close()
    fi.shutdown()


def test_a_missing_camera_and_no_rig_block_with_their_fixes(qapp, tmp_path):
    shots = shorts_fixture(tmp_path, angles=("fretboard", "wide"))
    (shots / "wide.jpg").unlink()
    fi = make_bridge(qapp, None, shots)
    fi.filmSection("metropolis-unison")
    cs = checked(qapp, fi)
    assert fi.state["section"] == "metropolis-unison" and fi.state["name"] == "Unison"
    assert cs["camera:wide"]["level"] == "fail" and "Moblin" in cs["camera:wide"]["fix"]
    assert cs["rig"]["level"] == "fail" and not fi.state["verdict"]["can_start"]
    assert FakeTuner.made == []  # no rig: no tuner on its input
    assert fi.act("start") == {"ok": False, "error": "The rig isn't running: open it in GuitarMood"}
    fi.shutdown()


def test_no_section_of_the_song_says_so(qapp, tmp_path):
    shorts_fixture(tmp_path)
    fi = make_bridge(qapp, FakeRouter(), tmp_path / "shots")
    fi.filmIt("not-a-song")
    assert fi.state["open"] and fi.state["message"] == "No Section of 'not-a-song' to film"
    fi.filmIt("metropolis-unison")  # a library Section id works too
    assert fi.state["section"] == "metropolis-unison"
    fi.shutdown()


def test_the_window_bridge_hands_film_it_to_the_panel():
    from guitarmood import app
    got = []
    b = SimpleNamespace(film=SimpleNamespace(filmIt=got.append))
    app.Bridge.filmIt(b, "metropolis")
    assert got == ["metropolis"]
    app.Bridge.filmIt(SimpleNamespace(film=None), "metropolis")  # no panel yet: nothing happens


def test_the_keeper_is_handed_off_once_with_its_framing(qapp, tmp_path, section, film):
    shots = shorts_fixture(tmp_path)
    practice.SECTION = section  # the session's Section (fixture `film` points SECTION there)
    router = FakeRouter()
    p = make(section, scorer=Scorer([scored(70, clean=True)]))
    router.practice = p
    fi = make_bridge(qapp, router, shots)
    fi.filmSection("solo")
    qwait(qapp, lambda: fi.state["checks"] and not fi.state["checking"])
    handed = []
    fi.keeperReady.connect(lambda d, s: handed.append((d, s)))
    p.film = filming.Session(p, "solo", takes=1)
    p.film.start()
    play_through(p)
    qwait(qapp, lambda: handed, timeout=10)
    st = fi.state["session"]
    assert st["state"] == "done" and handed == [(st["keeper"]["dir"], "solo")]
    assert fi.state["view"] == "session"
    framing = Path(st["keeper"]["dir"]) / "framing"
    assert framing.is_dir()  # the next session's framing reference
    for _ in range(5):
        qapp.processEvents()
        time.sleep(0.11)
    assert len(handed) == 1  # once
    b = fi.brief()
    assert b["session"]["keeper"] == {"n": 1, "score": 70, "clean": True} and "dir" not in json.dumps(b["session"])
    # the bindings FilmItPanel.qml reads, on the live object (experiments/d76/shots.py renders the panel itself)
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("filming", fi)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    readonly property var st: filming.state
    property string view: st.view
    property int of: st.session.of
    property int keeper: st.session.keeper.n
    property real score: st.session.takes[0].score
    property string state: st.session.state
    property bool canStart: !!st.verdict.can_start
    property string thumb: st.checks.filter(function (c) { return c.id.indexOf("camera:") === 0 })[0].thumb
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert (obj.property("view"), obj.property("of"), obj.property("keeper"), obj.property("score"), obj.property("state")) \
        == ("session", 1, 1, 70.0, "done")
    assert obj.property("canStart") is True and obj.property("thumb").startswith("file://")
    p.close()
    fi.shutdown()


# ---------------------------------------------------------------- the phone
class FakeBridge(QObject):
    shortsChanged = Signal()
    themeChanged = Signal()

    def __init__(self):
        super().__init__()
        self.shorts, self.colors, self.status = {"sections": [], "coach": {}}, {}, {"engine": "live"}

    def shortsAction(self, action, arg):
        pass


class FakeFilm(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.acts = []

    def brief(self):
        return {"open": True, "name": "Solo", "checks": [{"id": "rig", "label": "Rig", "level": "ok", "detail": "Live", "fix": ""}],
                "verdict": {"can_start": True}, "session": None}

    def act(self, arg):
        self.acts.append(arg)
        return {"ok": arg != "bad", "error": "" if arg != "bad" else "film: 'bad'?"}


def test_the_phone_sees_the_preflight_and_drives_the_session(qapp):
    from test_remote import act as post, fetch, token, base
    film = FakeFilm()
    rm = remote.Remote(FakeBridge(), SimpleNamespace(state={}), router=lambda: None, list_takes=lambda: [])
    rm.set_film(film)
    rm.setOn(True)
    try:
        code, _, body = fetch(qapp, f"{base(rm)}/api/state?t={token(rm)}")
        snap = json.loads(body)
        assert code == 200 and snap["film"]["name"] == "Solo" and snap["film"]["checks"][0]["level"] == "ok"
        assert post(qapp, rm, "film", "start") == {"ok": True, "error": "", "v": rm.current()[0]}
        assert post(qapp, rm, "film", "bad")["error"] == "film: 'bad'?"
        assert film.acts == ["start", "bad"]
        v = rm.current()[0]
        film.brief = lambda: {"open": True, "name": "Solo", "checks": [], "verdict": {}, "session": {"state": "recording"}}
        film.changed.emit()
        assert rm.current()[0] == v + 1 and rm.current()[1]["film"]["session"]["state"] == "recording"
    finally:
        rm.shutdown()
    lone = remote.Remote(FakeBridge(), SimpleNamespace(state={}), router=lambda: None, list_takes=lambda: [])
    assert lone.act("film", "start") == {"ok": False, "error": "FILM IT isn't here"}
    assert lone.snapshot()["film"] is None


def test_the_panel_says_where_the_other_takes_are():
    shown = []
    b = SimpleNamespace(_set=lambda message: shown.append(message))
    filming_bridge.FilmIt._on_settled(b, (0, "Solo: the other Takes stay, because the Short hasn't passed its check"))
    filming_bridge.FilmIt._on_settled(b, (0, ""))
    filming_bridge.FilmIt._on_settled(b, (1, ""))
    filming_bridge.FilmIt._on_settled(b, (2, ""))
    assert shown == ["Solo: the other Takes stay, because the Short hasn't passed its check",
                     "The Short passed its check: 1 other Take is in the trash", "The Short passed its check: 2 other Takes are in the trash"]
