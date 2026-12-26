"""GuitarMood's TAKES view (takes_bridge.py): the Takes listed with what they have, kept, deleted only
when asked twice, rendered through the queue, heard and published. Nothing plays, renders or uploads:
render.py, youtube.py and the players are stood in for."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def shorts(tmp_path, monkeypatch):
    section = tmp_path / "shorts" / "section.json"
    section.parent.mkdir()
    s = {"name": "As I Am solo", "record": str(tmp_path / "song.flac"), "cue": 320.0, "end": 370.0, "id": "as-i-am-solo"}
    section.write_text(json.dumps(s))
    monkeypatch.setattr(practice, "SECTION", section)
    folder = section.with_name("takes") / "as-i-am-solo"
    for name, n, angles, dropped in (("20261209-201502", 1, {"wide": "wide.mkv", "picking": "picking.ts"}, []),
                                     ("20261209-202233", 2, {"wide": "wide.mkv", "picking": None}, ["picking"])):
        d = folder / name
        d.mkdir(parents=True)
        for v in angles.values():
            if v:
                (d / v).write_bytes(b"x")
        (d / "take.json").write_text(json.dumps({"take": n, "section": s, "recorded": f"2026-12-09 20:{n}0:00",
                                                 "audio": [], "angles": angles, "dropped": dropped, "keeper": False}))
    return folder


def wait_for(qapp, cond, timeout=10):
    t = time.monotonic()
    while not cond():
        assert time.monotonic() - t < timeout, "timed out"
        qapp.processEvents()
        time.sleep(0.02)


def make(monkeypatch, status="Not signed in: no token"):
    from guitarmood import takes_bridge
    real_run = subprocess.run

    def run(cmd, **kw):
        if "youtube.py" in " ".join(map(str, cmd)) and "status" in cmd:
            return subprocess.CompletedProcess(cmd, 0, status + "\n", "")
        return real_run(cmd, **kw)
    monkeypatch.setattr(takes_bridge.subprocess, "run", run)
    stopped = []
    return takes_bridge.Takes(stop_practice=lambda: stopped.append(1)), stopped


def test_the_takes_are_listed_with_their_angles_newest_first(qapp, shorts, monkeypatch):
    tk, _ = make(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)
    two, one = tk.state["takes"]
    assert (two["take"], one["take"]) == (2, 1)
    assert two["angles"] == ["picking", "wide"] and two["dropped"] == ["picking"]
    assert one["angles"] == ["picking", "wide"] and not one["keeper"] and one["short"] == ""
    assert tk.state["youtube"]["signed_in"] is False
    tk.show("nope")
    assert tk.state["takes"] == []
    tk.close()


def test_keep_makes_the_keeper_and_delete_asks_first(qapp, shorts, monkeypatch):
    tk, _ = make(monkeypatch)
    tk.open("as-i-am-solo")
    one = next(t for t in tk.state["takes"] if t["take"] == 1)
    tk.keep(one["dir"])
    assert os.readlink(shorts / "keeper") == "20261209-201502"
    assert next(t for t in tk.state["takes"] if t["take"] == 1)["keeper"]
    two = next(t for t in tk.state["takes"] if t["take"] == 2)["dir"]
    tk.remove(two)
    assert tk.state["confirm"] == two and len(tk.state["takes"]) == 2  # only asked
    tk.cancelConfirm()
    tk.remove(two)
    tk.remove(two)
    assert [t["take"] for t in tk.state["takes"]] == [1] and tk.state["message"] == "In the trash: your file manager can put it back"
    assert [p.name for p in (Path(os.environ["GUITARMOOD_TRASH"]) / "Trash/files").iterdir()] == [Path(two).name]
    tk.close()


def test_render_queues_the_take(qapp, shorts, monkeypatch):
    from guitarmood import takes_bridge
    queued = []
    monkeypatch.setattr(takes_bridge.render, "queue_render", lambda d, spawn=None: queued.append(d))
    tk, _ = make(monkeypatch)
    tk.open("")
    d = tk.state["takes"][0]["dir"]
    tk.renderShort(d)
    assert queued == [d] and tk.state["message"].startswith("Rendering")
    tk.close()


def test_hear_mixes_once_then_plays_and_stops_practice(qapp, shorts, monkeypatch, tmp_path):
    from guitarmood import takes_bridge
    tk, stopped = make(monkeypatch)
    real_run = takes_bridge.subprocess.run
    made = []

    def run(cmd, **kw):
        if "render.py" in " ".join(map(str, cmd)):
            wav = os.path.join(cmd[-1], "preview.wav")
            real_run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2", wav], check=True)
            made.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real_run(cmd, **kw)
    monkeypatch.setattr(takes_bridge.subprocess, "run", run)

    class Player:
        def __init__(self, record, cue, end, speed, gain, ao=None, loop=True):
            self.args, self.closed = (record, cue, end, speed, gain, loop), False

        def alive(self):
            return not self.closed

        def close(self):
            self.closed = True
    monkeypatch.setattr(takes_bridge.practice, "Mpv", Player)
    tk.open("")
    d = tk.state["takes"][0]["dir"]
    tk.hear(d)
    wait_for(qapp, lambda: tk.state["playing"] == d)
    assert stopped == [1] and made and tk._player.args[1:] == (0.0, 2.0, 1.0, takes_bridge.PREVIEW_GAIN_DB, False)
    assert tk.state["busy"] == {}
    tk.stop()
    assert tk.state["playing"] == "" and tk._player is None
    tk.close()


def test_publishing_needs_a_sign_in_and_reads_youtube_py(qapp, shorts, monkeypatch):
    from guitarmood import takes_bridge
    tk, _ = make(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)
    d = tk.state["takes"][0]["dir"]
    tk.publish(d)
    assert tk.state["message"] == "Sign in to YouTube first"
    tk2, _ = make(monkeypatch, status="Signed in: Saada Guitar")
    tk2.open("")
    wait_for(qapp, lambda: tk2.state["youtube"] is not None)
    assert tk2.state["youtube"]["channel"] == "Saada Guitar"

    class Upload:
        def __init__(self, cmd, **kw):
            import io
            self.cmd = cmd
            self.stdout = io.StringIO("upload 40 %\nupload 100 %\nplaylist …\ncomment …\nUploaded (private): x\n")
            self.stderr = io.StringIO("")
            self.returncode = 0

        def wait(self):
            with open(os.path.join(self.cmd[-1], "youtube.json"), "w") as f:
                json.dump({"url": "https://youtu.be/X", "privacy": "private", "comment_id": "c"}, f)
            return 0
    monkeypatch.setattr(takes_bridge.subprocess, "Popen", Upload)
    tk2.publish(d)
    wait_for(qapp, lambda: tk2.state["message"].startswith("Uploaded"))
    t = next(x for x in tk2.state["takes"] if x["dir"] == d)
    assert t["youtube"] == {"url": "https://youtu.be/X", "privacy": "private", "comment": True, "thumbnail": False}
    tk.close()
    tk2.close()
