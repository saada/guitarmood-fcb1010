"""The mode bar (D105): PLAY · LEARN · FILM · TONE. The pedal's bank picks the mode (the router's LEARN and FILM
banks, any preset bank PLAY), a click picks the screen and nothing else, Esc goes back one level, and the
other agents' views are mounted when their files are there."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from guitarmood import app as gm
from guitarmood.audit import fixtures

QML = Path(__file__).resolve().parents[1] / "src/guitarmood/qml"
LOGS = Path(__file__).resolve().parent / "fixtures"


def test_the_views_are_found_by_their_files(tmp_path):
    assert gm.views(tmp_path) == {"doctor": False, "tone": False, "recap": False, "highway": False, "minigames": False,
                                  "gig": False}
    (tmp_path / "ToneView.qml").write_text("import QtQuick\nItem {}\n")
    assert gm.views(tmp_path)["tone"] and not gm.views(tmp_path)["doctor"]
    (tmp_path / "GigView.qml").write_text("import QtQuick\nItem {}\n")  # D110: GIG, the fifth mode
    assert gm.views(tmp_path)["gig"]


def test_the_shell_names_no_bank_and_keeps_one_escape():
    main = (QML / "Main.qml").read_text()
    # the mode follows rig.state.mode (state.py: the router's tables), never a bank typed here
    assert "st.mode === 9" not in main and not re.search(r"bank\s*===\s*[89]\b", main)
    assert main.count('sequence: "Escape"') == 1  # one Esc, win.back(): the top sheet, else one page
    keys = []
    for m in re.finditer(r"Shortcut \{\s*(sequence: \"([^\"]+)\"|sequences: \[([^\]]+)\])", main):
        keys += [m.group(2)] if m.group(2) else re.findall(r'"([^"]+)"', m.group(3))
    assert len(keys) == len(set(keys)), "a key bound twice is ambiguous in Qt: neither fires"
    bar = (QML / "ModeBar.qml").read_text()
    assert "rig.pressSwitch" not in bar and "rig.loadBank" not in bar  # a tab changes the screen only


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the fixture songs need ffmpeg")
def test_the_screen_follows_the_pedal_and_the_clicks(tmp_path_factory):
    root = tmp_path_factory.mktemp("modes-fixture")
    gate = tmp_path_factory.mktemp("modes-gate")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GUITARMOOD_", "QT_"))}
    env.update(fixtures.build(root))
    p = fixtures._paths(root)
    live, learn, film = (shlex.quote(str(LOGS / n)) for n in ("fcb-live.log", "fcb-learn.log", "fcb-film.log"))
    wait = lambda n: f"while [ ! -e {shlex.quote(str(gate / f'go{n}'))} ]; do sleep 0.05; done"
    chorus = " 24:0   Control change         15, controller 103, value 6"  # bank 6 SW7 (CC 103 = bank): a stomp, back in PLAY
    env.update({"QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "GUITARMOOD_AUDIT": str(tmp_path_factory.mktemp("a")),
                "GUITARMOOD_FILM_SHOTS": str(p["shots"]), "OMP_NUM_THREADS": "1",
                "GUITARMOOD_MIDI_SOURCE": "timeout 170 sh -c " + shlex.quote(  # never outlives a killed run
                    f"head -{fixtures.MIDI_LINES} {live}; {wait(1)}; cat {learn}; {wait(2)}; cat {film}; {wait(3)}; echo '{chorus}'; sleep 10")})
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_modes.py")), str(gate)], env=env,
                         cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=180)
    line = [x for x in out.stdout.splitlines() if x.startswith("[")]
    assert line, out.stderr[-3000:]
    s = dict((name, v) for name, v in json.loads(line[-1]))
    assert (s["start"]["mode"], s["start"]["pedal"]) == ("play", "play")
    # a click on a mode changes the screen only: no press, the same sound, the same bank
    for k in ("click LEARN", "click TONE"):
        assert (s[k]["presses"], s[k]["playing"], s[k]["bank"]) == (s["start"]["presses"], s["start"]["playing"], s["start"]["bank"])
    assert (s["click LEARN"]["mode"], s["click LEARN"]["learnStage"]) == ("learn", False)  # LEARN's home, at the laptop
    assert s["click TONE"]["mode"] == "tone"
    # the pedal into the LEARN bank: LEARN, on the practice stage; Esc goes back to LEARN's home, not out of LEARN
    assert (s["pedal bank 9"]["mode"], s["pedal bank 9"]["learnStage"]) == ("learn", True)
    assert (s["Esc"]["mode"], s["Esc"]["learnStage"]) == ("learn", False)
    # a click away while the pedal stays in LEARN: the screen goes, the pedal doesn't
    assert (s["click PLAY"]["mode"], s["click PLAY"]["pedal"]) == ("play", "learn")
    assert s["click PLAY"]["presses"] == s["Esc"]["presses"]
    # the FILM bank: FILM, with FILM IT's pre-flight open
    assert (s["pedal bank 8"]["mode"], s["pedal bank 8"]["page"], s["pedal bank 8"]["filmOpen"]) == ("film", "", True)
    assert (s["click SETUP"]["mode"], s["click SETUP"]["page"]) == ("film", "setup")  # SETUP is a page over the mode
    assert s["Esc 2"]["page"] == ""
    assert s["click status"]["doctor"] and s["click status"]["page"] == ""  # the status light opens the doctor's sheet
    assert not s["Esc doctor"]["doctor"] and s["Esc doctor"]["mode"] == "film"  # Esc closes it (HelpLayer's own Esc), nothing else
    # a preset bank: PLAY again (and leaving FILM closes the pre-flight)
    assert (s["pedal bank 6"]["mode"], s["pedal bank 6"]["page"], s["pedal bank 6"]["filmOpen"]) == ("play", "", False)
    assert s["Ctrl+2"]["mode"] == "learn" and s["Ctrl+4"]["mode"] == "tone"
    assert (s["S"]["mode"], s["S"]["page"]) == ("learn", "options")  # S: LEARN's practice options, as before


def test_the_audit_health_is_fixed(tmp_path, monkeypatch):
    """GUITARMOOD_HEALTH_STATE (D105): health and its vitals come from the file, and nothing live starts
    (no pw-top, journals or timer), so a rig running on the machine can't change an audit render."""
    import json as _json
    from guitarmood import health as health_mod
    state = fixtures.HEALTH["all"]
    f = tmp_path / "h.json"
    f.write_text(_json.dumps(state))
    monkeypatch.setenv("GUITARMOOD_HEALTH_STATE", str(f))
    started = []
    h = health_mod.Health(pwtop=lambda *a, **k: started.append("pw-top"), journals=True,
                          temp=lambda: started.append("temp"), sampler=object())
    h.start()
    assert h.state["warning"] == state["warning"] and h.state["latency_ms"] == 35.2 and "vitals" not in h.state
    assert h.vitals()["temp"] == 91.0 and not started and not h.journals and not h._timer.isActive()
    assert fixtures.env_for(tmp_path)["GUITARMOOD_HEALTH_STATE"].endswith("health-quiet.json")
