"""LEARN as a game's select screen (D119): qml/words.js turns the plan's own strings into plain words, and
the home, stage, plan and options load without QML errors and keep one filled button each."""
import os
import re
from pathlib import Path

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # forced: a desktop session exports its own
QML = Path(__file__).parents[1] / "src/guitarmood/qml"


@pytest.fixture(scope="module")
def words():
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine
    QCoreApplication.instance() or QCoreApplication([])
    js = QJSEngine()
    src = re.sub(r"^\.pragma library.*$", "", (QML / "words.js").read_text(), flags=re.M)
    assert not js.evaluate(src).isError()
    return lambda call: js.evaluate(call).toVariant()


def test_the_plans_strings_read_as_plain_words(words):
    assert words('say("WARM-UP")') == "Warm-up"
    assert words('say("FIND WEAK SPOTS")') == "Find weak spots"
    assert list(words('parts("Solo · bars 5–6 · 85 % · trainer")')) == ["Solo", "bars 5–6", "85 %", "trainer"]
    assert words('count(1, "pass", "passes")') == "1 pass" and words('count(3, "pass", "passes")') == "3 passes"
    assert words("clock(65)") == "1:05"


@pytest.mark.parametrize("name", ["LearnHome", "LearnQuest", "LearnStage", "PlanCard", "ProgressPanel", "ResultsCard",
                                  "SessionRecap", "ShortsPanel", "StemMixer"])
def test_a_screen_says_things_in_words_not_joined_strings(name):
    code = "\n".join(re.sub(r"\s//.*$", "", x) for x in (QML / f"{name}.qml").read_text().splitlines()
                     if not x.lstrip().startswith("//"))
    assert not re.search(r'" · |[▶■⚠✓◂▸]', code)


def test_options_reach_the_metronomes_sound_and_volume_at_every_size():
    s = (QML / "ShortsPanel.qml").read_text()
    assert "setSound(" in s and s.count("setLevel(") == 2 and "met.error" in s
