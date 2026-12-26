"""The phone page's question before an upload, pressed in a headless Chromium. On 127.0.0.1 with made-up data, about 10 s.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/remote/side/upload_page.py [PICTURE.png]

What GuitarMood does with the presses is app/phone_tests.blood and golden/app/window.py's phone_upload.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "runner/side")]
import leave  # noqa: E402

leave.nothing()
from blood_server import BINARY, PAGE  # noqa: E402

wrong = 0
e = "Night Song"
state = {
    "v": 1, "live": True, "engine": "live", "on": True, "take": None, "sections": [{"id": e, "name": e, "seconds": 9, "backing": True}], "current": e, "name": e, "hear": "song", "text": e,
    "coach": {"click": "off", "trainer": False, "speed": 0.7, "guide": 0, "hear_first": False, "guide_ok": True, "loop": None, "grid": True, "steady": True, "bars": [0, 1, 2], "progress": {"best": e, "streak": 1},
              "passes": [{"score": 80, "clean": True, "speed": 0.7}], "weak": {"top": [], "drill": None, "passes": 1, "min_passes": 4, "bars": []}, "last": {"score": 80, "clean": True, "speed": 0.7, "best": e}},
    "plan": {"state": "running", "step": 0, "steps": [{"title": e, "what": e, "why": e, "minutes": 5, "optional": False, "take": False, "state": e}], "minutes": 5, "main": e, "note": e, "left_s": 9, "ends_at": None,
             "counting": False, "up": False, "played": 1, "recap": {"lines": [e], "bests": [e]}},
    "film": {"open": True, "section": e, "name": e, "checks": [{"level": "fail", "label": e, "detail": e, "fix": e}], "message": e, "verdict": {"text": e, "can_start": False}, "session": None, "checking": False},
    "mix": {"ok": True, "on": True, "why": e, "custom": True, "parts": [{"part": "guitar", "label": e, "level": 50}]},
    "play": {"bank": 1, "title": e, "name": e, "playing": e, "facts": [e], "switches": [{"sw": 1, "kind": "preset", "label": e, "detail": e, "on": True}], "banks": [{"n": 1, "title": e, "name": e, "kind": "p", "sw": [{"sw": 1, "label": e, "kind": "preset"}]}]},
    "tone": {"name": e, "stem": e, "live": True, "why": e, "busy": "", "error": e, "shipped": False, "canUndo": True, "ab": {"ok": True, "on": "b"}, "words": [{"word": e, "does": e, "ok": True, "reason": e}],
             "last": {"word": e, "say": e, "heardS": 1, "diff": [e]}, "changes": [{"title": e, "ago": e, "undone": False}]},
    "takes": [{"id": "0123456789ab", "name": e, "section": e, "take": 1, "recorded": e, "seconds": 9, "keeper": False, "kept": False, "media": "guitar", "label": e, "short": True, "youtube": "", "qc": {"state": "ok", "line": e}}],
    "songs": [{"id": e, "title": e, "stage": e, "next": e, "enabled": True}], "colors": {"accent": "#7aa2f7"},
}
ASKED = {"ok": False, "error": "Not sent yet", "v": 1, "confirm": {"yes": "0123456789abcdef0123456789abcdef", "name": "Night Song solo · Take 1", "title": "<b>Night</b> Song, the solo", "channel": "Made Up", "privacy": "Private", "doubt": "it wasn't checked", "seconds": 60}}
# what the owner's finger does, half a second apart
PRESS = """
const press = (q, n) => setTimeout(() => { const b = document.querySelector(q); if (b) b.click(); }, n);
"""


def check(name, ok, detail=""):
    global wrong
    wrong += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {name} {detail if not ok else ''}", flush=True)


def pressed(presses, picture="", seconds=60):
    """-> what the server was asked, and the page's body afterwards."""
    asked = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        page = Path(d) / "page.html"
        text = PAGE.read_text()
        assert text.count("</script>") == 1
        page.write_text(text.replace("</script>", PRESS + "".join(f"press({json.dumps(q)}, {n});" for q, n in presses) + "</script>").replace("</body>", '<img id="hold" src="/media/0123456789ab" style="display:none"></body>'))
        p = subprocess.Popen([str(BINARY), "127.0.0.1", "0", str(page)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        port, codes = int(p.stdout.readline().split()[1]), []

        def say(line):
            p.stdin.write(line + "\n")
            p.stdin.flush()

        def read():
            for line in p.stdout:
                what, _, rest = line.rstrip("\n").partition(" ")
                if what == "code":
                    codes.append(rest)
                elif what == "media":  # a picture that takes its time keeps the page loading while it's pressed
                    threading.Timer(2.8, say, [f"media {rest.split()[0]} none"]).start()
                elif what == "ask":
                    n, who, body = rest.split(" ", 2)
                    body = json.loads(body)
                    if body["action"].startswith("take_"):
                        asked.append((who, body["action"], body["arg"]))
                    q = ASKED | {"confirm": ASKED["confirm"] | {"seconds": seconds}}
                    say(f"answer {n} {json.dumps(q if body['action'] == 'take_upload' else {'ok': True, 'error': '', 'v': 1})}")
        threading.Thread(target=read, daemon=True).start()
        say("pair")
        say("state " + json.dumps(state))
        while not codes:
            time.sleep(0.01)
        shot = [f"--screenshot={picture}", "--window-size=412,915"] if picture else ["--dump-dom"]
        dom = subprocess.run([chrome, "--headless", "--disable-gpu", f"--user-data-dir={d}/c", "--no-first-run", "--timeout=8000", *shot, f"http://127.0.0.1:{port}/?c={codes[0]}"], capture_output=True, text=True, timeout=40).stdout
        p.stdin.close()
        p.wait(3)
    return asked, dom


chrome = shutil.which("chromium") or shutil.which("google-chrome-stable")
if not chrome:
    print("no Chromium here: the page wasn't opened")
    sys.exit(0)
UP, YES, NO = "[data-up]", "#upyes", "#upno"
TAB = ("#nav-takes", 600)
asked, dom = pressed([TAB, (UP, 1000)])
box = re.search(r"<dialog id=\"upask\".*?</dialog>", dom, re.S)[0]
check("UPLOAD only asks", [x[1] for x in asked] == ["take_upload"] and " open" in box.split(">")[0], asked)
check("the question names the Short, the channel, Private and what the check said", all(x in box for x in ("&lt;b&gt;Night&lt;/b&gt; Song, the solo", "Night Song solo · Take 1", "Made Up", "Private", "it wasn't checked")), box)
asked, dom = pressed([TAB, (UP, 1000), (YES, 1500), (YES, 1501), (YES, 1700)])
check("Upload, pressed three times, says yes once, with the word it was given", [x[1:] for x in asked] == [("take_upload", "0123456789ab"), ("take_upload_yes", ASKED["confirm"]["yes"])], asked)
check("and every ask came from the same phone", len({x[0] for x in asked}) == 1 and asked[0][0] != "-", asked)
asked, dom = pressed([TAB, (UP, 1000), (NO, 1500), (YES, 1700)])
check("Cancel says nothing, and there's no Upload left to press", [x[1] for x in asked] == ["take_upload"], asked)
asked, dom = pressed([TAB, (UP, 1000), (YES, 2300)], seconds=1)
check("a question left alone goes away by itself", [x[1] for x in asked] == ["take_upload"] and "a minute old" in dom, asked)
if len(sys.argv) > 1:
    pressed([TAB, (UP, 1000)], sys.argv[1])
print(f"{wrong} wrong")
sys.exit(wrong > 0)
