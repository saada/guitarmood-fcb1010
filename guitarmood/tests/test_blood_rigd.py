"""`qtractor_rig.py host blood`: the Blood rigd with the Rust one behind it. Stand-ins and a scratch folder: no systemd, no sound."""

import json
import subprocess
from types import SimpleNamespace

import pytest
from guitarmood.board import qr

rig_host = qr.rig_host
WRAPPER = qr.RIG_HOST_DIR / "blood-host.sh"


def program(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return path


@pytest.fixture
def rig(tmp_path):
    blood, rust, config = tmp_path / "blood/rigd", tmp_path / "rust/rigd", tmp_path / "conf dir/config.json"
    config.parent.mkdir()
    config.write_text("{}")
    program(rust, 'echo "rust $*"\n')

    def start():
        r = subprocess.run([str(WRAPPER), str(blood), str(rust), str(config)], capture_output=True, text=True, timeout=10)
        return r.stdout.strip(), r.returncode
    return SimpleNamespace(blood=blood, rust=rust, config=config, note=config.parent / qr.BLOOD_NOTE, start=start, tmp=tmp_path)


def test_a_run_that_was_asked_to_stop_leaves_blood_in_place(rig):
    program(rig.blood, 'echo "blood $*"; rm "$RIGD_NOTE"\n')
    for _ in range(2):
        assert rig.start() == (f"blood run {rig.config}", 0)
    assert not rig.note.exists()


@pytest.mark.parametrize("end", ["exit 1", "kill -SEGV $$", "kill -ABRT $$", "kill -KILL $$", "exit 0"])
def test_after_any_other_end_the_rust_one_plays(rig, end):
    program(rig.blood, f"echo blood; {end}\n")
    assert rig.start()[0] == "blood"
    for _ in range(2):  # and goes on playing
        assert rig.start() == (f"rust run {rig.config}", 0)
    program(rig.blood, "echo another build\n")  # a new build gets a new chance
    assert rig.start()[0] == "another build"


def test_without_a_blood_build_or_a_place_for_the_note_the_rust_one_plays(rig):
    assert rig.start()[0].startswith("rust run")
    program(rig.blood, "echo blood\n")
    rig.note.mkdir()  # can't be written
    assert rig.start()[0].startswith("rust run")


def test_the_same_names_outside_and_off_by_default():
    src = "import rig_host as r; print(r.HOST, r.RIGD, r.PROCESS, r.CLIENT, r.GUITAR_IN)"
    def ask(env):
        import os
        import sys
        e = {k: v for k, v in os.environ.items() if k != "RIG_HOST"} | env
        return subprocess.run([sys.executable, "-c", src], cwd=qr.RIG_HOST_DIR.parent, env=e, capture_output=True, text=True).stdout.split()
    assert ask({"RIG_HOST": "blood"}) == ["blood", "True", "rigd", "rigd", "rigd-front:in"]
    assert ask({"HOME": "/nonexistent"})[0] == "rigd"


def test_choosing_builds_first_and_gives_another_chance(tmp_path, monkeypatch):
    switch, conf = tmp_path / "rig/host", tmp_path / "rigd"
    conf.mkdir()
    (conf / qr.BLOOD_NOTE).write_text("a build that died")
    monkeypatch.setattr(rig_host, "HOST_FILE", switch)
    monkeypatch.setattr(qr, "RIGD_DIR", conf)
    monkeypatch.setattr(qr, "pid", lambda: None)
    monkeypatch.setattr(qr.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="", returncode=1))  # nothing runs
    monkeypatch.delenv("RIG_HOST", raising=False)

    def broken():
        raise RuntimeError("no compiler")
    monkeypatch.setattr(qr, "build_blood_rigd", broken)
    with pytest.raises(SystemExit, match="nothing was changed: no compiler"):
        qr.choose_host("blood")
    assert not switch.exists() and (conf / qr.BLOOD_NOTE).exists()
    monkeypatch.setattr(qr, "build_blood_rigd", lambda: None)
    qr.choose_host("blood")
    assert rig_host.chosen() == "blood" and not (conf / qr.BLOOD_NOTE).exists()
    qr.choose_host("rigd")
    assert rig_host.chosen() == "rigd"


@pytest.mark.parametrize("builds", [True, False])
def test_up_and_down(tmp_path, monkeypatch, builds, capsys):
    calls, live = [], [None]

    def run(cmd, **k):
        calls.append(cmd)
        if cmd[0] == "systemd-run":
            live[0] = 77
            (tmp_path / "state.json").write_text(json.dumps({"pid": 77}))
        if cmd[:3] == ["systemctl", "--user", "stop"] and cmd[3] == "rigd":
            live[0] = None
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    def build():
        if not builds:
            raise RuntimeError("it broke")
    for name, value in {"RIGD_DIR": tmp_path, "RIGD_STATE": tmp_path / "state.json", "build": lambda: None, "build_rigd": lambda: None,
                        "build_blood_rigd": build, "pid": lambda: live[0], "qtractor_port": lambda: "128:0", "other_host_running": lambda: None,
                        "BLOOD_RIGD_BIN": tmp_path / "none/rigd"}.items():
        monkeypatch.setattr(qr, name, value)
    monkeypatch.setattr(rig_host, "HOST", "blood")
    monkeypatch.setattr(qr.subprocess, "run", run)
    qr.up(helper=False)
    unit = next(c for c in calls if c[0] == "systemd-run")
    assert "--unit=rigd" in unit and "Restart=on-failure" in unit and "StartLimitBurst=3" in unit
    assert unit[-4:] == [str(WRAPPER), str(tmp_path / "none/rigd"), str(qr.RIGD_BIN), str(tmp_path / "config.json")]
    said = capsys.readouterr().out
    assert "rigd up" in said and ("didn't build, the Rust one plays (it broke)" in said) == (not builds)
    qr.down()
    assert ["systemctl", "--user", "stop", "rigd"] in calls and "rigd stopped" in capsys.readouterr().out


def test_down_between_two_starts_stops_the_unit(monkeypatch):
    calls = []
    monkeypatch.setattr(rig_host, "HOST", "blood")
    monkeypatch.setattr(qr, "pid", lambda: None)
    monkeypatch.setattr(qr.subprocess, "run", lambda cmd, **k: calls.append(cmd) or SimpleNamespace(stdout="activating\n", returncode=0))
    qr.down()
    assert calls[-1] == ["systemctl", "--user", "stop", "rigd"]
