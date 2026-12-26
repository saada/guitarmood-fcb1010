"""Presets whose delay and room still play inside TONE3000, as every preset did before D121: what the
reload-and-patch path (turns.patch_preset), the DAW tails and verb_db's block rescaling are for. The rig's
own presets have their effects in `fx` now, so the tests of that path run on six of the old ones."""

import shutil
from pathlib import Path

FOLDER = Path(__file__).with_name("fixtures") / "rigs-d115"


def use(monkeypatch, tmp_path_factory):
    """load_rigs() reads the old presets, from a copy, for this test."""
    from guitarmood.board import t3k
    top = tmp_path_factory.mktemp("old-rigs") / "rigs"
    shutil.copytree(FOLDER, top)
    monkeypatch.setattr(t3k, "RIGS", top)
    monkeypatch.setattr(t3k, "TONE_CSV", top / "tone.csv")
    return top
