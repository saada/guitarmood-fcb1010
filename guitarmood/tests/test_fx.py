"""The effect kit (D119): Fx.off means every final state at once, and nothing runs or repaints at rest."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from guitarmood.audit import fixtures

HERE = Path(__file__).resolve().parent
QML = HERE.parent / "src/guitarmood/qml"


@pytest.fixture(scope="module")
def fx():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GUITARMOOD_", "QT_", "QSG_"))} | {"QT_QPA_PLATFORM": "offscreen"}
    p = subprocess.run([sys.executable, str(HERE / "qml_fx.py")], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0 and p.stdout.strip(), p.stderr[-3000:]
    assert "Error" not in p.stderr and "Unable to assign" not in p.stderr, p.stderr[-3000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_every_icon_in_the_contract_is_drawn(fx):
    assert fx["unknown"] == []
    names = ("gear search close check warn star star-empty play pause stop restart back menu note lock bolt trophy metronome zoom-in "
             "zoom-out camera guitar pedal mic flame arrow-left arrow-right arrow-up arrow-down").split()
    js = (QML / "icons.js").read_text()
    assert [n for n in names if f'"{n}": {{' not in js] == []


def test_the_pieces_move_and_land(fx):
    boom, early, settled = fx["boom"], fx["early"], fx["settled"]
    assert boom["sparks"] and boom["alive"] == 60  # 80 asked, `most` holds
    assert boom["shake"] and boom["counting"] and boom["enter"]
    assert boom["y"] == 60 and early["y"] == 60  # layout sees the final place from the start
    assert 10 < early["shown"] < 500
    assert settled["shown"] == 500 and settled["alive"] == 0 and settled["at"] == 60
    # the entrance gives the item's own opacity binding back, even when it changed on the way
    assert settled["opacity"] == pytest.approx(0.9)


def test_nothing_runs_or_repaints_at_rest(fx):
    assert fx["running"] == [] and fx["restFrames"] <= 1
    assert fx["ambientPlaying"] is False and fx["settled"]["ambient"] is True


def test_off_is_the_final_state_at_once(fx):
    for k in ("cut", "off"):
        s = fx[k]
        assert not (s["sparks"] or s["shake"] or s["counting"] or s["enter"]), k
        assert s["alive"] == 0 and s["shown"] == 500 and s["at"] == 60 and s["opacity"] == pytest.approx(0.9), k
    assert fx["offRunning"] == []


def test_the_kit_takes_its_time_from_fx():
    """No loop anywhere in the kit, and no Behavior without Fx's permission."""
    for f in [*QML.glob("Fx*.qml"), *QML.glob("Ui*.qml")]:
        text = f.read_text()
        assert "Animation.Infinite" not in text, f.name
        for m in re.finditer(r"^\s*Behavior on [\w.]+ \{(.*)$", text, re.M):
            assert "enabled: Fx." in m.group(1), f"{f.name}: {m.group(0).strip()}"


def _shell(tmp_path_factory, **extra):
    root = tmp_path_factory.mktemp("shell-fixture")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GUITARMOOD_", "QT_", "QSG_"))}
    env.update(fixtures.build(root))
    env.update({"QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "GUITARMOOD_AUDIT": str(tmp_path_factory.mktemp("a")),
                "OMP_NUM_THREADS": "1", **extra})
    p = subprocess.run([sys.executable, str(HERE / "qml_shell.py")], env=env, cwd=HERE.parent, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0 and p.stdout.strip(), p.stderr[-3000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the fixture songs need ffmpeg")


@needs_ffmpeg
def test_the_shell_moves_on_a_change_and_rests_after_it(tmp_path_factory):
    s = _shell(tmp_path_factory, GUITARMOOD_FX="1")
    for m, (mode, slide, anims, under, rest) in s["moved"].items():
        assert mode == m, "a click changes the screen at once"
        assert slide != 0 and anims, f"{m}: the plate comes from the last tab"
        assert under and rest == 0, f"{m}: and ends exactly under its own"
    assert s["rest"] == {"learn": [], "tone": [], "play": []}
    assert max(s["frames"].values()) <= 12, s["frames"]  # data refreshes, no 60 Hz tick
    assert s["tabbed"] == "modeTab_learn" and s["entered"] == "learn" and s["spaced"] == "setup"  # every tab and button by keyboard


@needs_ffmpeg
def test_a_still_picture_has_no_motion(tmp_path_factory):
    s = _shell(tmp_path_factory)  # GUITARMOOD_AUDIT alone: Fx.off
    for m, (mode, slide, anims, under, rest) in s["moved"].items():
        assert (mode, slide, anims, under) == (m, 0, [], True)
