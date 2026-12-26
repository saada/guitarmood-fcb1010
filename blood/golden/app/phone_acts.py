"""What remote.py answers to a phone's requests, and what it does then, on a made-up window -> phone_acts.jsonl (from blood/):

    PYTHONPATH=..:../guitarmood/src python golden/app/phone_acts.py >golden/app/phone_acts.jsonl

Nothing listens and nothing plays: `Remote.act` is called itself. app/phone_tests.blood asks Blood's phone page the same."""
import json
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402

qt = QCoreApplication([])
from guitarmood import remote  # noqa: E402

BOARD = json.loads((Path(__file__).parents[1] / "applogic/view.json").read_text())["board"]
DIRS = ["/t/one/20260101-100000", "/t/one/20260101-110000"]
did = []


class Of:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Bridge(QObject):
    shortsChanged = Signal()
    shorts = {"sections": [{"id": "one", "name": "One", "seconds": 9.0, "backing": True}, {"id": "two", "name": "Two", "seconds": 9.0, "backing": True}], "current": "one"}
    colors, status, state = {}, {"engine": "live"}, {}
    board = Of(banks={b["number"]: Of(title=b["title"], name=b["name"], kind="scenes", switches={s["sw"]: Of(label=s["label"], kind=s["kind"]) for s in b["switches"] if s["kind"] != "empty"})
                      for b in BOARD["banks"]})

    def shortsAction(self, action, arg):
        did.append(f"practice {action} {arg}".strip())

    def pressAt(self, bank, sw):
        did.append(f"press {bank} {sw}")


class Takes(QObject):
    """`says` is what the window's Takes makes of an upload: "" sends it, "confirm" asks first, anything else is its message."""

    def __init__(self, says, signed, confirm):
        super().__init__()
        self.says, self.state = says, {"confirm": confirm, "busy": {}, "youtube": {"signed_in": signed}}

    def keep(self, d):
        did.append(f"keep {d}")

    def remove(self, d):
        did.append(f"remove {d}")

    def upload(self, d, anyway):
        did.append(f"upload {d} {'anyway' if anyway else ''}".strip())
        if self.says == "confirm" and not anyway:
            self.state["upload_confirm"] = d
        elif self.says in ("", "confirm"):
            self.state["busy"] = {d: "uploading…"}
        else:
            self.state["message"] = self.says

    def cancelUpload(self):
        did.append("cancel upload")


class Tone(QObject):
    changed = Signal()

    def __init__(self, live, fresh):
        super().__init__()
        self.st = {"live": live, "why": "" if live else "The rig is off", "shipped": fresh, "canUndo": not fresh, "ab": {"ok": not fresh, "on": "b"},
                   "words": [{"word": "brighter", "ok": True, "reason": ""}, {"word": "drier", "ok": False, "reason": "this sound has no reverb to change"}, {"word": "tighter", "ok": False, "reason": ""}]}

    def brief(self):
        return self.st

    def follow(self):
        pass

    def say(self, w):
        did.append(f"tone say {w}")

    def ab(self, w):
        did.append(f"tone {w}")

    def toggleAB(self):
        did.append("tone a")  # it was on b

    def undoLast(self):
        did.append("tone undo")

    def reset(self):
        did.append("tone reset")


ONE = remote.take_id(DIRS[0])
ASKS = [(a, "") for a in ("practice", "slower", "faster", "next", "record", "discard", "drill", "refresh", "tone_open", "tone_undo", "tone_reset", "tone_sing", "quit", "rm -rf", "pitch", "select", "press", "loop", "mix")]
ASKS += [("click", x) for x in ("off", "count-in", "on", "loud", "")] + [("trainer", x) for x in ("on", "off", "maybe")] + [("hear", x) for x in ("song", "backing", "drums")]
ASKS += [("plan", x) for x in ("start", "next", "resume", "stop", "explode")] + [("guide", x) for x in ("0", "25", "50", "100", "75")] + [("hearfirst", x) for x in ("on", "off", "it's")]
ASKS += [("select", x) for x in ("two", "nobody", "../one")] + [("loop", x) for x in ("1-2", "12-3", "1-x", "1-2-3", "-1-2", "../../etc")]
ASKS += [("mix", x) for x in ("drums=40", "guitar=0", "vocals=100", "drums=101", "cowbell=10", "drums=-5", "drums=", "reset")]
ASKS += [("press", x) for x in ("1:1", "3:2", "1:4", "0:10", "0:11", "0:0", "9:1", "0", "../0:1", "1:2:3")]
ASKS += [("tone_word", x) for x in ("brighter", "drier", "tighter", "louder")] + [("tone_ab", x) for x in ("a", "b", "toggle", "c")]
ASKS += [(a, x) for a in ("take_keep", "take_delete", "take_upload", "take_upload_anyway") for x in (ONE, "nope", "")]

for name, router, says, signed, confirm, live, fresh in [
        ("live", True, "", True, "", True, False), ("asks", True, "confirm", True, DIRS[0], True, True),
        ("short", True, "No Short yet: it's still rendering", True, DIRS[1], True, False), ("off", False, "", False, "", False, False)]:
    r = remote.Remote(Bridge(), Takes(says, signed, confirm), router=lambda up=router: Of(practice=None) if up else None, list_takes=lambda: [])
    r.set_tone(Tone(live, fresh))
    r._media = {remote.take_id(d): {"dir": d, "media": None} for d in DIRS}
    r._refresh_takes = lambda: None
    for action, arg in ASKS:
        if name in ("asks", "short") and not action.startswith(("take_", "tone_")):
            continue
        if action == "take_upload_anyway" and name == "short":
            continue
        did.clear()
        r.takes.state = {**Takes(says, signed, confirm).state}
        got = r.act(action, arg)
        json.dump({"world": name, "action": action, "arg": arg, "error": got["error"], "did": list(did)}, sys.stdout, ensure_ascii=False)
        print()
