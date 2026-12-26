"""Golden data for SETUP's bridge: made-up folders read by onboarding_bridge.py, its answers kept.

    PYTHONPATH=.:guitarmood/src python blood/golden/window/make_onboarding.py > blood/golden/window/onboarding.json

Each case is a list of steps: files that appear or go, then one slot. Real-time priority is lowered to 40, then 0, in both runs.
"""
import json
import os
import random
import resource
import shutil
import sys
from pathlib import Path

import folder

ROOT = folder.ROOT
os.environ |= folder.ENV
from guitarmood import drops, onboarding  # noqa: E402
from guitarmood.onboarding_bridge import GetStarted  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication([])
import guitars  # noqa: E402
onboarding.interfaces = lambda: drops.usb_audio_devices(ROOT / "sys")
rnd = random.Random(70)
P = ("steps", "groups", "goodToKnow", "done", "total", "complete", "dismissed", "skipped", "firstRun", "chip")
cards = {"3-1.4": ("Scarlett 2i2 USB\n", "01"), "1-2": ("Webcam\n", "0e"), "3-2": ("", "01"), "usb9": ("Not a port", "01")}
MENU = [
    ("fcb.json", ["{}", '{"how": "guide"}', '{"how": "owner"}', '{"how": "pressed"}', '{"how": "x"}', "[1", None]),
    ("guitars/active", ["jp70\n", "mine", "voiced", "nobody", " ", None]),
    ("guitars/mine.json", ['{"name": "My “one”"}', '{"name": "Mine", "calibration": {"db": 1}}', "{}", None]),
    ("guitars/voiced.json", ['{"name": "Two", "voice": "v2", "voices": [{"id": "v1", "calibration": {"a": 1}}, {"id": "v2"}]}',
                            '{"name": "Two", "voice": "v9", "voices": [{"id": "v1", "calibration": {"a": 1}}, {"id": "v2"}]}']),
    ("records/Song.one.mp3", ["x", None]), ("records/b.FLAC", ["x", None]), ("records/.mp3", ["x"]), ("records/notes.txt", ["x"]), ("records/dir.wav/in", ["x"]),
    ("records/backing/Song.rig.flac", ["x"]), ("records/backing/b.v2.flac", ["x", None]), ("records/backing/other.flac", ["x"]),
    ("shorts/backing-queue/1.json", ['{"state": "waiting"}', '{"state": "done"}', "{"]), ("shorts/backing-queue/2.json", ['{"state": "paused"}', None]),
    ("shorts/sections/a.json", ["{}", None]), ("shorts/sections/b.json", ["{}", None]),
    ("shorts/practice-log.jsonl", ["", '{"score": null}\n', '{"score": 71}\n\nbad\n{"score": 88.25}\n', '{"score": 100}', '{"a": 1}\n{"b": 2}\n', None]),
    ("shorts/angles.json", ["[]", '["a"]', '{"angles": ["a", "b"]}', "{", None]),
    ("shorts/takes/s1/t1/take.json", ["{}", None]), ("shorts/takes/s1/t2/take.json", ["{}", None]), ("shorts/takes/s2/keeper", ["->t1", None]), ("shorts/takes/s2/t1/take.json", ["{}"]),
    ("youtube/token.json", ["made-up", None]), ("youtube/client_secret.json", ["made-up", None]),
    ("t3k.json", ['{"access_token": "made-up"}', '{"refresh_token": "made-up"}', '{"access_token": ""}', None]),
    ("cache/a.m4a", ["x", None]),
    ("onboarding.json", ['{"heard": {"in_db": -18.5, "at": "2025-12-01 20:15"}, "who": "é"}', '{"heard": {}, "seen": true}', '{"skipped": ["phone", "song"], "dismissed": true}', "[]", "{", None]),
]
cases = []
for c in range(30):
    if c in (10, 20):
        resource.setrlimit(resource.RLIMIT_RTPRIO, (0, 40 if c == 10 else 0))
    shutil.rmtree(ROOT, ignore_errors=True)
    ROOT.mkdir(parents=True)
    phones, sent, steps, last, g = [0], [], [], {}, None
    for n in range(8):
        files = {}
        for name, texts in rnd.sample(MENU, 0 if c == 0 and n == 0 else rnd.choice([2, 6, len(MENU) if n == 0 else 9])):
            files[name] = rnd.choice(texts)
        for port in rnd.sample(sorted(cards), rnd.choice([0, 0, 1, 3])):
            files["sys/" + port] = list(cards[port])
        if n > 0 and rnd.random() < 0.1:
            files["shorts/takes/s1"] = "locked"
        folder.put(files)
        phones[0] = rnd.choice([0, 0, 0, 1, 2])
        slot, args = ("start", []) if g is None else rnd.choice(
            [("refresh", []), ("refresh", []), ("setOpen", [True]), ("setOpen", [False]), ("setDismissed", [rnd.random() < 0.5]),
             ("setSkipped", [rnd.choice(["song", "phone", "pedal", "take"]), rnd.random() < 0.7])])
        sent.clear()
        if g is None:
            g = GetStarted(phones=lambda: phones[0])
            g.changed.connect(lambda: sent.append(1))
        else:
            getattr(g, slot)(*args)
        props = json.loads(json.dumps({k: getattr(g, k) for k in P}))
        words = [{k: r.pop(k) for k in ("id", "group", "groupTitle", "title", "why", "how", "required")} for r in props["steps"]]
        flags = ROOT / "onboarding.json"
        steps.append({"files": files, "slot": slot, "args": args, "phones": phones[0], "sent": len(sent), "timer": g._timer.interval(),
                      "props": {k: v for k, v in props.items() if last.get(k) != v}, "flags": flags.read_text() if flags.exists() else None})
        last = props
        folder.unlock()
    cases.append(steps)
folder.unlock()
shutil.rmtree(ROOT, ignore_errors=True)
json.dump({"format": 1, "words": words, "cases": cases}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
