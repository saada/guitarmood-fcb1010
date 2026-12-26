"""Golden data for blood/rigapp/guitar_screen.blood: app.py's guitar slots on made-up clicks. Listeners and saves are stand-ins.

    HOME=/tmp/empty QT_QPA_PLATFORM=offscreen PYTHONPATH=.:guitarmood/src python blood/golden/rigapp/make_guitar.py [--check]
"""
import json
import random
import sys
import types
from pathlib import Path

from guitarmood import app

HERE = Path(__file__).resolve().parent
R = random.Random(45)
CLASS = next(c for c in vars(app).values() if isinstance(c, type) and "startCalibration" in vars(c))
SLOTS = ("selectGuitar", "selectVoice", "deleteGuitar", "startCalibration", "finishCalibration", "cancelCalibration", "applyCalibration", "measureNoise", "cancelNoise", "_on_noise",
         "saveToneReference", "_on_calib")


def run():
    log, c = [], app.calibrate
    fail = [""]
    g = c.guitars

    def listener(kind):
        def make(gid, _):
            log.append([kind, gid])
            x = types.SimpleNamespace(guitar_id=gid, fingerprint=None, thread=types.SimpleNamespace(is_alive=lambda: x.alive), alive=True, finish=lambda: log.append(["stop"]),
                                      cancel=lambda: log.append(["cancel " + kind]), start=lambda: x)
            return x
        return make

    def save(kind):
        def f(result, guitar, *more):
            log.append([kind, guitar["id"], *(m or "" for m in more)])
            if fail[0]:
                raise ValueError(fail[0])
            return {"id": "saved"}
        return f
    fakes = types.SimpleNamespace(load_all=lambda: [], active_id=lambda: "jp70", active=lambda: {"id": "jp70"}, get=lambda i: {"id": i}, set_active=lambda i: i == "saved" or log.append(["select", i]),
                                  set_voice=lambda i, v: log.append(["voice", i, v]), delete=lambda i: log.append(["delete", i]), REFERENCE="jp70", summary=g.summary)
    c2 = types.SimpleNamespace(guitars=fakes, PLAY_SECONDS=c.PLAY_SECONDS, NOISE_SECONDS=c.NOISE_SECONDS, Calibration=listener("listen"), NoiseMeasure=listener("quiet"),
                               apply=save("keep"), apply_gate=save("gate"), gm=types.SimpleNamespace(save_tone_reference=lambda _: log.append(["tone"])))
    app.calibrate = c2
    b = types.SimpleNamespace(closing=False, calibration=None, noise=None, _calibv=None, _noisev=None, _guitarsv={}, guitarsChanged=types.SimpleNamespace(emit=lambda: None),
                              engine=types.SimpleNamespace(set_guitar=lambda _: None), _refresh_guitars=lambda: None, _on_status=lambda s: log.append(["warn", s["warning"]]),
                              _calib=types.SimpleNamespace(emit=None), _noise=types.SimpleNamespace(emit=None))
    for n in SLOTS:
        setattr(b, n, types.MethodType(vars(CLASS)[n], b))
    match = lambda: {"gain_db": R.choice((0.0, -2.5, 3.0)), "eq_db": [R.choice((0.0, 1.5, -6.0)) for _ in range(6)]}
    steps = []
    for _ in range(60):
        op, text, more, patch = R.choice(("select", "voice", "delete", "start", "start", "finish", "cancel", "keep", "keep", "measure", "measure", "cancelNoise", "tone", "tone", "calib", "calib", "calib", "calib",
                                          "noise", "noise", "noise", "over", "over", "noiseOver", "noiseOver", "closing")), R.choice(("", "jp70", "boden")), R.choice(("", " New One ", "x")), None
        fail[0] = R.choice(("", "", "disk full"))
        if op == "closing" and R.random() < 0.8 or op == "tone" and b._calibv is None:  # its button only shows with a result
            continue
        log.clear()
        if op == "calib":
            patch = R.choice(({"phase": "listening", "played": 3.5, "note": "E2"}, {"phase": "analysing"}, {"phase": "cancelled"}, {"phase": "error", "detail": "no audio"},
                              {"phase": "done", "result": {"matches": {"level": match()}}}, {"phase": "done", "result": {"matches": {"level": match(), "tone": match()}}}))
            if b.calibration is None:
                continue
            b._on_calib(patch)
        elif op == "noise":
            patch = R.choice(({"phase": "listening", "elapsed": 1.5}, {"phase": "cancelled"}, {"phase": "done", "result": {"ok": True}}, {"phase": "done", "result": {"ok": False, "warning": "a string rang"}}))
            b._on_noise(patch)
        elif op == "over":
            if b.calibration:
                b.calibration.alive, b.calibration.fingerprint = False, {"x": 1} if more else None
        elif op == "noiseOver":
            if b.noise:
                b.noise.alive = False
        elif op == "closing":
            b.closing = not b.closing
        else:
            {"select": lambda: b.selectGuitar(text), "voice": lambda: b.selectVoice(text, "v1"), "delete": lambda: b.deleteGuitar(text), "start": lambda: b.startCalibration(text), "finish": b.finishCalibration,
             "cancel": b.cancelCalibration, "keep": lambda: b.applyCalibration(more and "tone" or "level", more), "measure": lambda: b.measureNoise(text), "cancelNoise": b.cancelNoise, "tone": b.saveToneReference}[op]()
        steps.append(json.loads(json.dumps({"op": op, "text": text, "more": more, "patch": patch, "fail": fail[0], "log": log, "calibration": b._calibv, "noise": b._noisev})))
    app.calibrate = c
    return steps


if __name__ == "__main__":
    path, text = HERE / "guitar.json", json.dumps({"runs": [run() for _ in range(25)]}, ensure_ascii=False, separators=(",", ":")) + "\n"
    if "--check" in sys.argv:
        same = path.is_file() and path.read_text() == text
        print("guitar:", "same" if same else "the Python answers differently now")
        sys.exit(0 if same else 1)
    path.write_text(text)
    print(f"guitar: {len(text.encode())} bytes")
