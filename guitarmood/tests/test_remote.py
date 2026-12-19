"""The phone remote (remote.py, experiments D67): no request gets in without the token, every
action reaches the window's own objects on the Qt thread, and the state the phone sees is the
SHORTS panel's. The server listens on localhost only (conftest), and nothing plays."""

import json
import threading
import time
import urllib.error
import urllib.request

import pytest
from PySide6.QtCore import QObject, Signal

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
from guitarmood import remote

import practice  # noqa: E402


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


SHORTS = {
    "sections": [{"id": "as-i-am-solo", "name": "As I Am solo", "seconds": 42.5, "backing": True},
                 {"id": "unison", "name": "The unison", "seconds": 18.0, "backing": False}],
    "current": "as-i-am-solo", "name": "As I Am solo", "hear": "song", "text": "Practice 65 % · 1/2 As I Am solo",
    "coach": {"click": "count-in", "trainer": True, "speed": 0.65, "loop": [1, 2], "grid": True, "steady": True,
              "bars": [10.0, 12.0, 14.0, 16.0], "clean_rule": practice.CLEAN_RULE, "clean_run": 3,
              "passes": [{"score": 71.2, "clean": False, "speed": 0.6, "hit": 40, "expected": 50, "extra": 6,
                          "pitch_ok": 0.9, "timing": {"within_25ms": 0.6}, "bars": []},
                         {"score": 88.4, "clean": True, "speed": 0.65, "hit": 48, "expected": 50, "extra": 2,
                          "pitch_ok": 0.97, "timing": {"within_25ms": 0.8},
                          "bars": [{"bar": 0, "start": 10.0, "hit": 1.0}, {"bar": 1, "start": 12.0, "hit": 0.7}]}]},
}


class FakeBridge(QObject):
    """The Bridge's face to the remote: what SHORTS reads, and its shortsAction."""
    shortsChanged = Signal()
    themeChanged = Signal()

    def __init__(self):
        super().__init__()
        self.shorts = json.loads(json.dumps(SHORTS))
        self.colors = {"background": "#101010", "cyan": "#00ffff", "not_a_key_we_send": "#123456"}
        self.status = {"engine": "live"}
        self.calls = []

    def shortsAction(self, action, arg):
        self.calls.append((action, arg, threading.current_thread() is threading.main_thread()))
        self.shorts = {**self.shorts, "text": f"did {action} {arg}".strip()}  # Practice answers through the router
        self.shortsChanged.emit()


class FakeTakes(QObject):
    def __init__(self):
        super().__init__()
        self.state = {"confirm": ""}
        self.calls = []

    def keep(self, d):
        self.calls.append(("keep", d, threading.current_thread() is threading.main_thread()))

    def remove(self, d):
        self.calls.append(("remove", d, threading.current_thread() is threading.main_thread()))
        self.state = {"confirm": "" if self.state["confirm"] == d else d}


class FakePractice:
    on = True
    take = {"n": 3, "state": "pending", "section": {"name": "As I Am solo"}}


class FakeRouter:
    practice = FakePractice()


def a_take(tmp_path, name="20261209-201502", n=1, short=False, preview=False, rig=True, record=True):
    d = tmp_path / "takes" / "as-i-am-solo" / name
    d.mkdir(parents=True)
    audio = {"rig": None, "di": None, "record": None}
    if rig:
        audio["rig"] = str(d / "Rig Print-1.wav")
        (d / "Rig Print-1.wav").write_bytes(b"RIFF")
    if record:
        audio["record"] = str(d / "Record Print-1.wav")
        (d / "Record Print-1.wav").write_bytes(b"RIFF")
    if preview:
        (d / "preview.wav").write_bytes(b"RIFF")
    if short:
        (d / "short.mp4").write_bytes(bytes(range(256)) * 40)  # 10 240 bytes
    return {"dir": str(d), "name": "As I Am solo", "section": "as-i-am-solo", "take": n, "recorded": f"2026-12-09 20:1{n}",
            "seconds": 42.0, "is_current_keeper": n == 1, "keeper": n == 1, "audio": audio,
            "short": str(d / "short.mp4") if short else None}


@pytest.fixture
def rm(qapp, tmp_path):
    takes = [a_take(tmp_path, "20261209-202233", 2, short=True), a_take(tmp_path, "20261209-201502", 1)]
    r = remote.Remote(FakeBridge(), FakeTakes(), router=lambda: FakeRouter(), list_takes=lambda: takes)
    r.setOn(True)
    assert r.state["on"], r.state
    yield r
    r.shutdown()


def base(r):
    return r.state["url"].split("/?t=")[0]


def token(r):
    return r.state["url"].split("/?t=")[1]


def fetch(qapp, url, data=None, headers=None, timeout=5):
    """An HTTP request from another thread while this (the Qt) thread runs its events, as the app's would.
    -> (status, headers, body)."""
    out = {}

    def run():
        req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                out["r"] = (resp.status, dict(resp.headers), resp.read())
        except urllib.error.HTTPError as e:
            out["r"] = (e.code, dict(e.headers), e.read())
    t = threading.Thread(target=run)
    t.start()
    end = time.monotonic() + timeout + 1
    while t.is_alive():
        assert time.monotonic() < end, "timed out"
        qapp.processEvents()
        time.sleep(0.002)
    return out["r"]


def act(qapp, r, action, arg=""):
    code, _, body = fetch(qapp, f"{base(r)}/api/action?t={token(r)}", {"action": action, "arg": arg})
    assert code == 200
    return json.loads(body)


# ---------------------------------------------------------------- the token
def test_nothing_gets_in_without_the_token(qapp, rm):
    b, t = base(rm), token(rm)
    for path in ("/", "/api/state", "/api/events", "/media/abc"):
        assert fetch(qapp, b + path)[0] == 403
        assert fetch(qapp, b + path + "?t=" + t[:-1] + "x")[0] == 403
    code, _, _ = fetch(qapp, b + "/api/action", {"action": "practice"})
    assert code == 403
    code, _, _ = fetch(qapp, b + "/api/action?t=nope", {"action": "practice"})
    assert code == 403
    assert rm.bridge.calls == []  # nothing reached Practice
    code, headers, page = fetch(qapp, f"{b}/?t={t}")
    assert code == 200 and headers["Content-Type"].startswith("text/html") and b"GUITARMOOD" in page
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert fetch(qapp, f"{b}/api/state", headers={"X-Token": t})[0] == 200


def test_a_new_on_is_a_new_token_and_off_ends_the_old_one(qapp, rm):
    old_url, old = rm.state["url"], token(rm)
    rm.setOn(False)
    assert rm.state == {**rm.state, "on": False, "url": "", "qr": []}
    rm.setOn(True)
    assert token(rm) != old and rm.state["url"] != old_url
    assert fetch(qapp, f"{base(rm)}/api/state?t={old}")[0] == 403
    assert fetch(qapp, f"{base(rm)}/api/state?t={token(rm)}")[0] == 200


def test_the_window_gets_the_url_as_a_qr_code(rm):
    rows = rm.state["qr"]
    assert len(rows) >= 21 and (len(rows) - 17) % 4 == 0 and all(len(x) == len(rows) for x in rows)
    assert set("".join(rows)) == {"0", "1"}
    assert rm.state["url"].startswith("http://127.0.0.1:") and len(token(rm)) >= 20


# ---------------------------------------------------------------- the actions
@pytest.mark.parametrize("action,arg", [("practice", ""), ("slower", ""), ("faster", ""), ("next", ""),
                                        ("record", ""), ("discard", ""), ("click", "off"), ("click", "count-in"),
                                        ("click", "on"), ("trainer", "on"), ("trainer", "off"), ("hear", "backing"),
                                        ("select", "unison"), ("loop", "1-2"), ("loop", ""), ("drill", ""),
                                        ("plan", "start"), ("plan", "next"), ("plan", "resume"), ("plan", "stop")])
def test_each_action_reaches_the_bridge_on_the_qt_thread(qapp, rm, action, arg):
    res = act(qapp, rm, action, arg)
    assert res["ok"], res
    assert rm.bridge.calls == [(action, arg, True)]
    # its answer already carries Practice's word
    code, _, body = fetch(qapp, f"{base(rm)}/api/state?t={token(rm)}")
    assert json.loads(body)["text"] == f"did {action} {arg}".strip() and json.loads(body)["v"] >= res["v"]


@pytest.mark.parametrize("action,arg", [("click", "loud"), ("trainer", "maybe"), ("hear", "drums"), ("select", "nope"),
                                        ("loop", "1-x"), ("loop", "../../etc"), ("rm -rf", ""), ("take_keep", "nope"),
                                        ("plan", "explode")])
def test_anything_else_is_refused_and_reaches_nothing(qapp, rm, action, arg):
    res = act(qapp, rm, action, arg)
    assert not res["ok"] and res["error"]
    assert rm.bridge.calls == [] and rm.takes.calls == []


def test_keep_and_delete_reach_the_takes_view_on_the_qt_thread(qapp, rm):
    two, one = rm.snapshot()["takes"]
    assert act(qapp, rm, "take_keep", two["id"])["ok"]
    assert rm.takes.calls == [("keep", rm._media[two["id"]]["dir"], True)]
    rm.takes.calls.clear()
    assert act(qapp, rm, "take_delete", one["id"])["ok"]  # the phone asked twice already: the view's two presses
    d = rm._media[one["id"]]["dir"]
    assert rm.takes.calls == [("remove", d, True), ("remove", d, True)] and rm.takes.state["confirm"] == ""


def test_a_bad_request_is_a_400(qapp, rm):
    def run():
        req = urllib.request.Request(f"{base(rm)}/api/action?t={token(rm)}", data=b"{not json", method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
        except urllib.error.HTTPError as e:
            out.append(e.code)
    out = []
    t = threading.Thread(target=run)
    t.start()
    while t.is_alive():
        qapp.processEvents()
        time.sleep(0.002)
    assert out == [400]


# ---------------------------------------------------------------- the state
def test_the_state_is_what_shorts_shows(qapp, rm):
    code, headers, body = fetch(qapp, f"{base(rm)}/api/state?t={token(rm)}")
    s = json.loads(body)
    assert code == 200 and headers["Cache-Control"] == "no-store"
    assert s["live"] is True and s["on"] is True and s["engine"] == "live"
    assert s["take"] == {"n": 3, "state": "pending", "name": "As I Am solo"}
    assert [x["id"] for x in s["sections"]] == ["as-i-am-solo", "unison"] and s["current"] == "as-i-am-solo"
    assert (s["hear"], s["text"]) == ("song", "Practice 65 % · 1/2 As I Am solo")
    co = s["coach"]
    assert (co["click"], co["trainer"], co["speed"], co["loop"], co["bars"]) == ("count-in", True, 0.65, [1, 2], [10.0, 12.0, 14.0, 16.0])
    assert co["clean_rule"] == practice.CLEAN_RULE
    assert co["passes"] == [{"score": 71.2, "clean": False, "speed": 0.6}, {"score": 88.4, "clean": True, "speed": 0.65}]
    last = co["last"]  # the breakdown SHORTS shows
    assert (last["score"], last["clean"], last["hit"], last["expected"], last["extra"], last["pitch_ok"],
            last["timing"]["within_25ms"]) == (88.4, True, 48, 50, 2, 0.97, 0.8)
    assert [b["hit"] for b in last["bars"]] == [1.0, 0.7]
    two, one = s["takes"]
    assert (two["take"], two["media"], two["keeper"]) == (2, "short", False)
    assert (one["take"], one["media"], one["label"], one["keeper"], one["kept"]) == (1, "heard", "as heard", True, True)
    assert "dir" not in one  # no paths go to the phone
    assert s["colors"] == {"background": "#101010", "cyan": "#00ffff"}
    assert s["plan"]["steps"] == [] and abs(s["now"] - time.time()) < 5  # TODAY'S PLAN (D74), and the laptop's clock


def test_no_rig_means_not_live(qapp, tmp_path):
    r = remote.Remote(FakeBridge(), FakeTakes(), router=lambda: None, list_takes=lambda: [])
    s = r.snapshot()
    assert (s["live"], s["on"], s["take"], s["takes"]) == (False, False, None, [])
    # Practice needs the router: the phone hears so instead of a press that goes nowhere
    for action, arg in (("practice", ""), ("faster", ""), ("click", "on"), ("trainer", "on"), ("loop", ""), ("plan", "start")):
        assert not r.act(action, arg)["ok"]
    assert r.act("select", "unison")["ok"] and r.act("hear", "backing")["ok"]  # the files alone, as SHORTS does
    assert [c[:2] for c in r.bridge.calls] == [("select", "unison"), ("hear", "backing")]


def test_the_event_stream_sends_each_change(qapp, rm):
    got, stop = [], threading.Event()

    def listen():
        with urllib.request.urlopen(f"{base(rm)}/api/events?t={token(rm)}", timeout=5) as resp:
            assert resp.headers["Content-Type"] == "text/event-stream"
            for line in resp:
                if line.startswith(b"data: "):
                    got.append(json.loads(line[6:]))
                if len(got) >= 2 or stop.is_set():
                    return
    t = threading.Thread(target=listen, daemon=True)
    t.start()
    end = time.monotonic() + 5
    while not got or rm.state["clients"] != 1:  # the window counts the phone
        assert time.monotonic() < end
        qapp.processEvents()
        time.sleep(0.005)
    rm.bridge.shorts = {**rm.bridge.shorts, "text": "Pass · 91.0 · clean"}
    rm.bridge.shortsChanged.emit()  # Practice scored a pass
    while len(got) < 2:
        assert time.monotonic() < end
        qapp.processEvents()
        time.sleep(0.005)
    stop.set()
    assert got[1]["text"] == "Pass · 91.0 · clean" and got[1]["v"] == got[0]["v"] + 1
    rm.setOn(False)  # OFF ends the stream
    t.join(3)
    assert not t.is_alive()


def test_an_unchanged_state_is_not_sent_again(rm):
    v = rm.current()[0]
    rm._publish()
    rm._publish()
    assert rm.current()[0] == v


# ---------------------------------------------------------------- a Take on the phone
def test_a_short_is_served_in_ranges_for_safari(qapp, rm):
    two = rm.snapshot()["takes"][0]
    url = f"{base(rm)}/media/{two['id']}?t={token(rm)}"
    code, headers, body = fetch(qapp, url)
    assert code == 200 and headers["Content-Type"] == "video/mp4" and len(body) == 10240
    assert headers["Accept-Ranges"] == "bytes"
    code, headers, body = fetch(qapp, url, headers={"Range": "bytes=0-1"})
    assert code == 206 and body == bytes([0, 1]) and headers["Content-Range"] == "bytes 0-1/10240"
    code, headers, body = fetch(qapp, url, headers={"Range": "bytes=-3"})
    assert code == 206 and body == bytes([253, 254, 255])
    assert fetch(qapp, url, headers={"Range": "bytes=20000-"})[0] == 416
    assert fetch(qapp, f"{base(rm)}/media/nope?t={token(rm)}")[0] == 404


def test_what_the_phone_plays_of_a_take(tmp_path):
    assert remote.media_of(a_take(tmp_path, "a", short=True))[0] == "short"
    assert remote.media_of(a_take(tmp_path, "b", preview=True))[:2] == ("mix", [str(tmp_path / "takes/as-i-am-solo/b/preview.wav")])
    assert remote.media_of(a_take(tmp_path, "c"))[0] == "heard"
    assert remote.media_of(a_take(tmp_path, "d", record=False))[2] == "guitar only"
    assert remote.media_of(a_take(tmp_path, "e", rig=False, record=False)) is None


def test_the_phone_copy_is_made_once_and_mixes_two_sources(tmp_path):
    t = a_take(tmp_path, "a")
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        open(cmd[-1], "wb").write(b"m4a")
        return type("R", (), {"returncode": 0, "stderr": ""})()
    srcs = [t["audio"]["rig"], t["audio"]["record"]]
    out = remote.phone_copy(srcs, run=run)
    assert out.read_bytes() == b"m4a" and out.parent == remote.cache_dir() and str(out.parent).startswith(str(tmp_path.parent))
    assert remote.phone_copy(srcs, run=run) == out and len(calls) == 1
    cmd = calls[0]
    assert cmd[cmd.index("nice"):cmd.index("nice") + 3] == ["nice", "-n", "19"] and any("amix=inputs=2" in a for a in cmd)
    assert cmd.count("-threads") == 2  # one thread (D66), not one per core


@pytest.mark.parametrize("header,size,want", [(None, 100, None), ("bytes=0-9", 100, (0, 9)), ("bytes=90-", 100, (90, 99)),
                                              ("bytes=-10", 100, (90, 99)), ("bytes=50-500", 100, (50, 99)),
                                              ("bytes=100-", 100, None), ("bytes=5-1", 100, None), ("items=0-1", 100, None)])
def test_byte_ranges(header, size, want):
    assert remote.byte_range(header, size) == want


# ---------------------------------------------------------------- PLAY, TONE and the mixer (D102)
class FakeSwitch:
    def __init__(self, label, kind):
        self.label, self.kind = label, kind


class FakeBank:
    def __init__(self, title, n):
        self.title, self.name, self.kind = title, f"{title} name", "scenes"
        self.switches = {1: FakeSwitch(f"{title} clean", "scene"), 2: FakeSwitch(f"{title} lead", "scene"),
                         6: FakeSwitch("Wah", "toggle")}


class PlayBridge(FakeBridge):
    stateChanged = Signal()

    def __init__(self):
        super().__init__()
        self.board = type("Board", (), {"banks": {0: FakeBank("Maiden", 0), 3: FakeBank("Purple", 3)}})()
        self.state = {"bank": 0, "title": "Maiden", "name": "Maiden name", "playing": "Maiden lead", "facts": ["Key E"],
                      "switches": [{"sw": 2, "kind": "scene", "label": "Maiden lead", "detail": "", "on": True,
                                    "known": True, "last": True, "cover": "/a/path/not/for/the/phone.jpg"}]}
        self.presses = []

    def pressAt(self, bank, sw):
        self.presses.append((bank, sw, threading.current_thread() is threading.main_thread()))


class FakeTone(QObject):
    changed = Signal()

    def __init__(self, live=True):
        super().__init__()
        self.calls, self.follows = [], 0
        self.st = {"stem": "01-maiden", "name": "Maiden lead", "live": live, "why": "" if live else "Display only",
                   "busy": "", "error": "", "shipped": False, "canUndo": True, "ab": {"ok": True, "on": "b"},
                   "words": [{"word": "brighter", "does": "3.5k +1", "ok": True, "reason": "", "diff": []},
                             {"word": "drier", "does": "", "ok": False, "reason": "this sound has no reverb to change"}],
                   "last": {"word": "brighter", "say": "brighter", "heardS": 0.08,
                            "diff": [{"text": "3.5 kHz presence +0 dB → +1 dB"}], "ms": {"loaded": 80}},
                   "changes": [{"id": "x", "title": "brighter (3.5 kHz +1 dB)", "ago": "1 min ago", "undone": False, "lines": []}]}

    def brief(self):
        return self.st

    def follow(self):
        self.follows += 1

    def say(self, w):
        self.calls.append(("say", w))

    def ab(self, w):
        self.calls.append(("ab", w))

    def toggleAB(self):
        self.calls.append(("toggle",))

    def undoLast(self):
        self.calls.append(("undo",))

    def reset(self):
        self.calls.append(("reset",))


def test_play_shows_the_playing_sound_and_presses_like_the_pedal(qapp):
    r = remote.Remote(PlayBridge(), FakeTakes(), router=lambda: FakeRouter(), list_takes=lambda: [])
    pl = r.snapshot()["play"]
    assert (pl["bank"], pl["playing"], pl["facts"]) == (0, "Maiden lead", ["Key E"])
    assert [b["n"] for b in pl["banks"]] == [0, 3] and [x["sw"] for x in pl["banks"][1]["sw"]] == [1, 2, 6]
    assert "cover" not in pl["switches"][0]  # no paths go to the phone
    assert r.act("press", "3:2")["ok"] and r.bridge.presses == [(3, 2, True)]
    for bad in ("3:4", "9:1", "0:11", "0", "../0:1"):  # an empty switch, no such bank, no such switch, junk
        assert not r.act("press", bad)["ok"]
    assert r.bridge.presses == [(3, 2, True)]
    off = remote.Remote(PlayBridge(), FakeTakes(), router=lambda: None, list_takes=lambda: [])
    assert not off.act("press", "0:1")["ok"] and off.bridge.presses == []


def test_tone_on_the_phone_is_the_windows_words(qapp):
    r = remote.Remote(FakeBridge(), FakeTakes(), router=lambda: FakeRouter(), list_takes=lambda: [])
    t = FakeTone()
    r.set_tone(t)
    tone = r.snapshot()["tone"]
    assert tone["name"] == "Maiden lead" and [w["word"] for w in tone["words"]] == ["brighter", "drier"]
    assert tone["last"]["diff"] == ["3.5 kHz presence +0 dB → +1 dB"] and tone["last"]["heardS"] == 0.08
    assert tone["changes"] == [{"title": "brighter (3.5 kHz +1 dB)", "ago": "1 min ago", "undone": False}]
    assert r.act("tone_word", "brighter")["ok"]
    assert r.act("tone_word", "drier")["error"] == "this sound has no reverb to change"
    assert not r.act("tone_word", "louder")["ok"]
    assert r.act("tone_ab", "a")["ok"] and r.act("tone_ab", "toggle")["ok"] and not r.act("tone_ab", "c")["ok"]
    assert r.act("tone_undo", "")["ok"] and r.act("tone_reset", "")["ok"]
    assert t.calls == [("say", "brighter"), ("ab", "a"), ("toggle",), ("undo",), ("reset",)]
    assert r.act("tone_open", "")["ok"] and t.follows == 1
    r.setOn(True)  # while a phone has TONE open, each publish follows the playing preset
    try:
        assert t.follows >= 2
    finally:
        r.shutdown()
    shown = FakeTone(live=False)
    q = remote.Remote(FakeBridge(), FakeTakes(), router=lambda: FakeRouter(), list_takes=lambda: [])
    q.set_tone(shown)
    assert q.act("tone_word", "brighter")["error"] == "Display only: nothing was changed" and shown.calls == []


def test_the_mixer_reaches_practice_and_nothing_else(qapp, rm):
    assert rm.snapshot()["mix"]["parts"] == []  # SHORTS without a mixer: an empty card
    assert act(qapp, rm, "mix", "drums=40")["ok"] and act(qapp, rm, "mix", "reset")["ok"]
    for bad in ("drums=140", "cowbell=10", "drums=-5", "drums="):
        assert not act(qapp, rm, "mix", bad)["ok"]
    assert [c[:2] for c in rm.bridge.calls] == [("mix", "drums=40"), ("mix", "reset")]
