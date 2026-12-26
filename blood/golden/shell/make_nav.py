"""What Main.qml's own navigation does with made-up presses: its functions, handlers and shortcuts, cut out of the file and
run in Qt's JavaScript engine. One line a walk in nav.jsonl: the steps, and the screen after each.

    QT_QPA_PLATFORM=offscreen python blood/golden/shell/make_nav.py [--check]
"""

import json
import random
import re
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QJSEngine

HERE = Path(__file__).resolve().parent
QML = (HERE.parents[2] / "guitarmood/src/guitarmood/qml/Main.qml").read_text()
FUNCS = ("go push toggle pickMode back open openVibe filmFollow pipelineGo openFromGuide openSearch retuneTo retune showDoctor").split()
EXPRS = "practicing learnStage highwayOn highwayWide notesPane anySheet modeKeys gigBusy filmingNow homeOf".split()
PAGES = "options studio notes progress pipeline games takes vibe cameras setup drops fcb".split()
NAMES = PAGES + ("play learn film tone gig learn-home learn-stage shorts getstarted doctor guitars history pitch setlist search plan phone "
                 "done recap nowhere").split()
SHEETS = "guitarsOpen searchOpen pitchOpen setlistOpen historyOpen planOpen phoneOpen".split()

BASE = {"pedal": "play", "practicing": False, "pinned": False, "highway": True, "tone_view": True, "gig_view": True, "gig_busy": False,
        "listening": False, "recap": "idle", "short": False, "game_back": False, "roomy": False, "typing": False, "typing_notes": False,
        "up": -1, "down": -1, "pitch": 0, "pitch_busy": False, "lowest": -12, "highest": 12, "instant": True}


def block(start):
    """From `start`'s first { to its partner."""
    i = QML.index("{", start)
    depth = 0
    for j in range(i, len(QML)):
        depth += {"{": 1, "}": -1}.get(QML[j], 0)
        if depth == 0:
            return QML[i:j + 1]
    raise ValueError(start)


def function(name, after=0):
    i = QML.index(f"function {name}(", after)
    return QML[i:QML.index("{", i)].replace(f"function {name}", f"function {name}", 1) + block(i)


def expression(name):
    """A readonly property's value, which can go on over lines that begin with an operator."""
    i = QML.index(f" {name}: ", QML.index(f"readonly property")) if name != "modeKeys" else QML.index("var modeKeys: ") + 3
    lines = QML[i + len(name) + 3:].split("\n")
    out = re.sub(r"\s//.*", "", lines[0])
    for x in lines[1:]:
        if not re.match(r"\s*(&&|\|\||\?|:|games:)", x) and out.count("(") == out.count(")"):
            break
        out += " " + re.sub(r"\s//.*", "", x).strip()
    return out


def shortcuts():
    """key -> (enabled, what it does), from the one-line Shortcut items and G's."""
    out = {}
    for m in re.finditer(r"Shortcut \{\s*sequences?: (\[[^\]]*\]|\"[^\"]*\")(?:;|\n)\s*(?:enabled: ([^;\n]*)(?:;|\n)\s*)?onActivated: (.*?)\s*\}\n", QML):
        keys = json.loads(m[1]) if m[1][0] == "[" and m[1] != "[" else [json.loads(m[1])]
        for k in keys:
            out[k] = (m[2] or "true", m[3])
    return out


def script():
    state = QML.index("function onStateChanged() {\n            if (rig.state.mode")
    handler = block(state)
    film = QML.index("function onStateChanged() { if (filming.state.open")
    keys = shortcuts()
    assert len(keys) >= 28, sorted(keys)
    getters = "\n".join(f"Object.defineProperty(win, '{n}', {{get() {{ with (win) {{ return ({expression(n)}) }} }}}})" for n in EXPRS)
    return f"""
var calls = [], f = {{}}
var win = {{pedalMode: 'play', _mode: 'play', _trail: [], learnPick: 'auto', notesBeside: true, guitarsOpen: false, searchOpen: false,
  pitchOpen: false, historyOpen: false, setlistOpen: false, planOpen: false, phoneOpen: false, _pending: null, activeFocusItem: null}}
var filming = {{state: {{open: false, session: null}},
  filmSection(x) {{ filming.state.open = true }}, close() {{ filming.state.open = false }}}}
var rig = {{state: {{}}, shorts: {{plan: {{state: ''}}}}, guitars: {{}},
  shortsAction(a, b) {{ calls.push('shorts ' + a + ' ' + b) }}, pressSwitch(n) {{ calls.push('press ' + n) }},
  loadBank(n) {{ calls.push('bank ' + n) }}, toggleTuner() {{ calls.push('tuner') }}, setTuning(n) {{ calls.push('tuning ' + n) }}}}
var doctor = {{open: false, setOpen(x) {{ doctor.open = x }}}}
var highway = {{pinned: false}}, views = {{}}
var gig = {{state: {{busy: false}}, setShown(x) {{ gig.shown = x; }}, shown: false}}
var games = {{state: {{phase: 'pick'}}}}
var gamesLoader = {{item: {{back() {{ if (f.game_back) calls.push('game back'); return !!f.game_back }}}}}}
var sessionRecap = {{phase: 'idle', done() {{ calls.push('recap done') }}}}
var session = {{cancel() {{ calls.push('recap cancel') }}}}
var shortsPanel = {{planOpen: false, phoneOpen: false}}, takesPanel = {{previewOpen: false}}
var takes = {{closeShort() {{ calls.push('close short') }}, renderShort(t) {{ calls.push('render ' + t) }}}}
var vibePanel = {{openAs(k, w) {{ calls.push('vibe ' + k + ' ' + w) }}}}, searchPanel = {{open() {{ calls.push('focus') }}}}
var studio = {{selectSong(s) {{ calls.push('song ' + s) }}, queueBacking(s) {{ calls.push('backing ' + s) }}}}
var pipeline = {{refresh() {{ calls.push('refresh') }}, filmIt(s) {{ calls.push('film ' + s) }}, openShort(t) {{ calls.push('short ' + t) }}}}
var undoHistory = {{undoLast() {{ calls.push('undo') }}, redoLast() {{ calls.push('redo') }}}}
var Qt = {{openUrlExternally(u) {{ calls.push('url ' + u) }}}}
var retuneTimer = {{restart() {{ calls.push('settle ' + (win.pitch.instant ? 200 : 900)) }}}}
var notesPanel = {{typing: false}}
win.views = views
win.highwayPinned = false
Object.defineProperty(win, 'page', {{get() {{ return win._trail.length ? win._trail[win._trail.length - 1] : '' }}}})
Object.defineProperty(win, 'mode', {{get() {{ return win._mode }}, set(m) {{
  if (m === win._mode) return; win._mode = m; win.filmFollow(); gig.setShown(m === 'gig') }}}})
Object.defineProperty(win, 'trail', {{get() {{ return win._trail }}, set(t) {{
  const was = win.page; win._trail = t; if (win.page !== was) win.filmFollow() }}}})
Object.defineProperty(win, 'pendingSt', {{get() {{ return win._pending }}, set(x) {{ win._pending = x }}}})
Object.defineProperty(win, 'doctorUp', {{get() {{ return doctor.open }}}})
Object.defineProperty(win, 'recapUp', {{get() {{ return sessionRecap.phase !== 'idle' }}}})
win.doc = doctor
win.st = rig.state
{getters}
Object.defineProperty(win, 'notesRoom', {{get() {{ return !!f.roomy && !win.highwayWide }}}})
{chr(10).join(f"win.{n} = (function() {{ with (win) {{ return ({function(n)}) }} }})()" for n in FUNCS)}
var onPedal = function() {{ with (win) {{ (function() {handler})() }} }}
var onFilm = function() {{ with (win) {{ (function() {block(film)})() }} }}
var keys = {{}}
{chr(10).join(f"keys[{json.dumps(k)}] = [function() {{ with (win) {{ return ({e}) }} }}, function() {{ with (win) {{ {a} }} }}]" for k, (e, a) in keys.items() if "(index" not in a)}
function facts(x) {{
  f = x
  const practised = win.practicing
  rig.shorts.playing = x.practicing
  win.highwayPinned = x.pinned; views.highway = x.highway; views.tone = x.tone_view; views.gig = x.gig_view; gig.state.busy = x.gig_busy
  rig.guitars.calibration = x.listening ? {{phase: 'listening'}} : null
  sessionRecap.phase = x.recap; takesPanel.previewOpen = x.short
  win.typing = x.typing || x.typing_notes; notesPanel.typing = x.typing_notes
  win.pitch = {{st: x.pitch, phase: x.pitch_busy ? 'applying' : 'live', lowest: x.lowest, highest: x.highest, instant: x.instant}}
  rig.state.up = x.up < 0 ? null : {{number: x.up}}; rig.state.down = x.down < 0 ? null : {{number: x.down}}
  if (win.practicing && !practised && win.learnPick === 'home') win.learnPick = 'auto'
  rig.state.mode = x.pedal; onPedal()
}}
function key(k) {{
  const digit = '1234567890'.indexOf(k), ctrl = /^Ctrl\\+([1-9])$/.exec(k)
  if (k.length === 1 && digit >= 0) {{ if (!win.typing) rig.pressSwitch(digit + 1); return }}
  if (ctrl) {{ if (+ctrl[1] <= win.modeKeys.length) win.pickMode(win.modeKeys[+ctrl[1] - 1]); return }}
  if (keys[k][0]()) keys[k][1]()
}}
function step(s) {{
  calls = []
  const w = s.op
  if (w === 'facts') facts(s.facts)
  else if (w === 'filming') {{ filming.state.open = s.a === 'open'; filming.state.session = s.b ? {{state: s.b}} : null; onFilm() }}
  else if (w === 'go') win.go(s.a, s.b)
  else if (w === 'push') win.push(s.a)
  else if (w === 'toggle') win.toggle(s.a)
  else if (w === 'pick') win.pickMode(s.a)
  else if (w === 'back') win.back()
  else if (w === 'open') win.open(s.a)
  else if (w === 'guide') win.openFromGuide(s.a)
  else if (w === 'pipeline') win.pipelineGo({{kind: s.a, song: s.b, section: s.b, take: s.b, url: s.b, state: s.c, enabled: true}})
  else if (w === 'vibe') win.openVibe(s.a, s.b)
  else if (w === 'stage') {{ win.go('learn', ''); win.learnPick = 'stage' }}
  else if (w === 'key') key(s.a)
  else if (w === 'settle') {{ const st = win.pendingSt; win.pendingSt = null; if (st !== null && st !== win.pitch.st) rig.setTuning(st) }}
  else if (w === 'options') {{ shortsPanel.planOpen = s.a === 'plan'; shortsPanel.phoneOpen = s.a === 'phone' }}
  const sheets = {json.dumps(SHEETS)}.map(x => win[x] ? 1 : 0).join('')
  return [win.mode, win.trail.join(','), win.learnPick, sheets, doctor.open ? 1 : 0, shortsPanel.planOpen ? 1 : 0, shortsPanel.phoneOpen ? 1 : 0,
          win.notesBeside ? 1 : 0, win.pendingSt === null ? '-' : win.pendingSt, win.learnStage ? 1 : 0, win.highwayWide ? 1 : 0,
          win.notesPane ? 1 : 0, filming.state.open ? 1 : 0, gig.shown ? 1 : 0, calls.join(';')].join('|')
}}
"""


def walks(rnd, keys):
    base = BASE
    modes = ["play", "learn", "film", "tone", "gig"]
    every = list(keys) + list("1234567890") + [f"Ctrl+{i}" for i in range(1, 7)]
    for n in range(260):
        f = dict(base, highway=rnd.random() < .8, tone_view=rnd.random() < .8, gig_view=rnd.random() < .8, roomy=rnd.random() < .5)
        steps = [{"op": "facts", "facts": dict(f)}]
        if n % 10 == 0:  # the mini-games on LEARN's bank, and GIG while a song plays
            f.update(pedal="film"), steps.append({"op": "facts", "facts": dict(f)})
            steps.append({"op": "open", "a": rnd.choice(["games", "gig"])})
            f.update(pedal="learn", gig_busy=rnd.random() < .5), steps.append({"op": "facts", "facts": dict(f)})
        for _ in range(rnd.randrange(8, 20)):
            op = rnd.choices(["facts", "key", "open", "go", "push", "toggle", "pick", "back", "guide", "pipeline", "vibe", "stage", "settle",
                              "options", "filming"], [16, 30, 14, 3, 5, 3, 6, 14, 5, 5, 1, 2, 3, 3, 4])[0]
            s = {"op": op}
            if op == "facts":
                for k in rnd.sample(["pedal", "practicing", "pinned", "gig_busy", "listening", "recap", "short", "game_back", "roomy", "typing",
                                     "typing_notes", "up", "down", "pitch", "pitch_busy", "instant"], rnd.choice([1, 1, 2, 3])):
                    f[k] = {"pedal": lambda: rnd.choice(["play", "learn", "film", "gig"]), "recap": lambda: rnd.choice(["idle", "idle", "arming", "finishing"]),
                            "up": lambda: rnd.choice([-1, 2, 9]), "down": lambda: rnd.choice([-1, 0, 4]), "pitch": lambda: rnd.choice([-12, -11, -1, 0, 0, 3, 12]),
                            }.get(k, lambda: rnd.random() < (.2 if k.startswith("typing") else .5))()
                if f["pedal"] == "gig" and not f["gig_view"]:
                    f["pedal"] = "learn"
                s["facts"] = dict(f)
            elif op == "key":
                s["a"] = rnd.choice(["Escape", "Ctrl+Tab"] + every)
            elif op == "open":
                s["a"] = rnd.choice(NAMES)
            elif op == "go":
                s["a"] = rnd.choice(modes[:4])
                s["b"] = rnd.choice([""] + PAGES)
            elif op in ("push", "toggle"):
                s["a"] = rnd.choice(PAGES)
            elif op == "pick":
                s["a"] = rnd.choice(modes[:5 if f["gig_view"] else 4] + ["learn"])
            elif op == "guide":
                s["a"] = rnd.choice("fcb guitars studio shorts phone takes cameras history vibe pipeline pitch doctor nothing".split())
            elif op == "pipeline":
                s.update(a=rnd.choice("studio backing plan practise film render preview url nothing".split()), b=rnd.choice(["x1", "x1", ""]),
                         c=rnd.choice(["ready", "paused", "done"]))
            elif op == "vibe":
                s.update(a="tune", b="3,4")
            elif op == "options":
                s["a"] = rnd.choice(["plan", "phone", ""])
            elif op == "filming":
                s.update(a=rnd.choice(["open", "shut"]), b=rnd.choice(["", "recording", "between", "done"]))
                if s["a"] == "shut" and s["b"] in ("recording", "between"):  # filming_bridge.close() never leaves this
                    s["b"] = ""
            steps.append(s)
        yield steps


def main():
    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
    src, lines, rnd = script(), [], random.Random(7)
    for steps in walks(rnd, shortcuts()):
        js = QJSEngine()
        r = js.evaluate(src)
        if r.isError():
            sys.exit(f"{r.toString()} line {r.property('lineNumber').toInt()}")
        for s in steps:
            r = js.evaluate(f"step({json.dumps(s)})")
            if r.isError():
                sys.exit(f"{s}: {r.toString()} line {r.property('lineNumber').toInt()}")
            s["want"] = r.toString()
            if s["op"] == "facts":  # only what isn't as Facts begins
                s["facts"] = {k: v for k, v in s["facts"].items() if v != BASE[k]}
        lines.append(json.dumps(steps, separators=(",", ":")))
    out = "\n".join(lines) + "\n"
    if "--check" in sys.argv:
        sys.exit(0 if out == (HERE / "nav.jsonl").read_text() else "nav.jsonl isn't what Main.qml does now: run this without --check")
    (HERE / "nav.jsonl").write_text(out)
    print(len(lines), "walks,", sum(len(json.loads(x)) for x in lines), "steps,", len(out), "bytes")


if __name__ == "__main__":
    main()
