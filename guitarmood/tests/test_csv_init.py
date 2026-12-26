"""`tone3000.py csv --init`: a sheet written from the JSONs loads, and says what the JSONs say."""

import json
import shutil

from guitarmood.board import t3k


def test_the_sheet_csv_init_writes_loads_and_changes_nothing(tmp_path, monkeypatch):
    for f in t3k.RIGS.glob("*.json"):
        shutil.copy(f, tmp_path)
    monkeypatch.setattr(t3k, "RIGS", tmp_path)
    monkeypatch.setattr(t3k, "TONE_CSV", tmp_path / "tone.csv")
    alone = {f.stem: t3k.tone_settings(t3k.apply_tone(json.loads(f.read_text()) | {"_file": f.name}, t3k.empty_sheet()))
             for f in tmp_path.glob("*.json")}
    t3k.tone_csv_init()
    together = {t3k.rig_stem(r): t3k.tone_settings(r) for r in t3k.load_rigs() if t3k.rig_stem(r) in alone}
    for settings in (*alone.values(), *together.values()):
        settings.pop("hicut_hz")  # a DAW setting: the sheet's `*` row is where it starts
    assert together == alone
