"""Run by test_filming.py on a small disk of its own: the other Takes when that disk is full, then with room again."""
import json
import os
import shutil
import sys
from pathlib import Path

disk, repo = Path(sys.argv[1]), sys.argv[2]
os.environ.update(GUITARMOOD_TRASH=str(disk / "data"), SHORTS_SECTION=str(disk / "shorts/section.json"), SHORTS_NO_WORKER="1")
sys.path.insert(0, repo)
import filming  # noqa: E402
import qc  # noqa: E402

takes = disk / "shorts/takes/solo"
names = ["keeper-one", "other-one", "other-two"]
for n in names:
    (takes / n).mkdir(parents=True)
    (takes / n / "take.json").write_text(json.dumps({"take": 1, "section": {"id": "solo", "name": "Solo"}, "keeper": n == "keeper-one"}))
    (takes / n / "rig.wav").write_bytes(b"x" * 100_000)
k = takes / names[0]
(k / "short.mp4").write_bytes(b"mp4")
qc.write(k, {"ok": True, "rule": qc.RULE, "problems": []})
film = filming.sessions_dir()
film.mkdir(parents=True)
rec = film / "20261211T200000.json"
rec.write_text(json.dumps({"state": "rendering", "section": "solo", "keeper": str(k), "others": [str(takes / n) for n in names[1:]], "takes": []}))

fill = disk / "fill"
with fill.open("wb", buffering=0) as f:
    try:
        while True:
            f.write(b"0" * 4096)
    except OSError:
        pass
assert shutil.disk_usage(disk).free == 0
said = []
gone = filming.settle(log=said.append)
print(gone, said)
trash = disk / "data/Trash/files"
for n in names:
    at = [d for d in (takes / n, trash / n) if d.is_dir()]
    assert len(at) == 1 and (at[0] / "rig.wav").stat().st_size == 100_000, n
assert gone == [] and said and "stay" in said[0], (gone, said)
assert json.loads(rec.read_text())["state"] == "rendering"  # the session file is whole too
fill.unlink()
assert len(filming.settle()) == 2 and sorted(p.name for p in trash.iterdir()) == names[1:]
