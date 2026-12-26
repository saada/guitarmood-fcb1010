"""Calibrating a guitar: today's Python and `guitarmood guitar` on the same made-up takes, what they say and what they save.

    uv run --project guitarmood python blood/golden/app/guitar.py APP SCRATCH     SCRATCH: an empty folder

No microphone: the recorder is `cat` of a made-up take (GUITARMOOD_CAPTURE_SOURCE). No rig: aconnect and aseqsend are stand-ins that
write down what they were asked. HOME is SCRATCH's own.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

REPO = Path(__file__).resolve().parents[3]
APP, SCRATCH = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]).resolve()
HOMES = {who: SCRATCH / who for who in ("python", "blood")}
os.environ["HOME"] = str(HOMES["python"])
os.environ["XDG_CONFIG_HOME"] = str(HOMES["python"] / ".config")
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src"), str(REPO / "blood/golden/rigapp")]
import numpy as np  # noqa: E402

import guitar_match as gm  # noqa: E402
import guitars  # noqa: E402
import make_match as made  # noqa: E402
from guitarmood import calibrate as cal  # noqa: E402

checks, wrong = 0, 0


def ok(what, good, detail=""):
    global checks, wrong
    checks += 1
    if not good:
        wrong += 1
        print("  wrong:", what, str(detail)[:600])


def same(a, b, at=""):
    """The first difference, "" for none. Times are each program's own."""
    if at.endswith((".at", ".saved_at", ".elapsed")):
        return ""
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return f"{at}: {sorted(a.keys() ^ b.keys())}"
        return next((d for k in a if (d := same(a[k], b[k], f"{at}.{k}"))), "")
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{at}: {len(a)} and {len(b)}"
        return next((d for i, (x, y) in enumerate(zip(a, b)) if (d := same(x, y, f"{at}[{i}]"))), "")
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return "" if abs(a - b) <= 1e-6 * max(1.0, abs(a)) else f"{at}: {a} and {b}"
    return "" if a == b else f"{at}: {a!r} and {b!r}"


def saved(who):
    folder = HOMES[who] / ".config/guitarmood/guitars"
    return {f.name: json.loads(f.read_text()) if f.suffix == ".json" else f.read_text() for f in sorted(folder.glob("*")) if f.is_file()}


def blood(env, *args, says=""):
    """Its lines. `says` is pressed once it has measured, as the window does."""
    p = subprocess.Popen([APP, "guitar", *args], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    lines = []
    for x in p.stdout:
        lines.append(json.loads(x))
        if lines[-1].get("phase") == "done":
            p.stdin.write(says)
            p.stdin.close()
    p.wait(20)
    return lines, p.stderr.read()


def main():
    if SCRATCH.exists() and any(SCRATCH.iterdir()):
        sys.exit(f"{SCRATCH} isn't empty")
    bin_ = SCRATCH / "bin"
    bin_.mkdir(parents=True)
    log = SCRATCH / "calls"
    log.touch()
    (bin_ / "aconnect").write_text(f"#!/bin/sh\necho \"aconnect $*\" >> {log}\nprintf \"client 14: 'Midi Through' [type=kernel]\\nclient 131: 'Stand-in rig' [type=user,pid=1]\\n\"\n")
    (bin_ / "aseqsend").write_text(f"#!/bin/sh\necho \"aseqsend $*\" >> {log}\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    env = {"HOME": str(HOMES["blood"]), "PATH": f"{bin_}:/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": os.environ.get("TZ", "")}
    env = {k: v for k, v in env.items() if v}
    for h in HOMES.values():
        (h / ".config/guitarmood/guitars").mkdir(parents=True)

    made.R.seed(7)
    open_ = [35, 40, 45, 50, 55, 59, 64]
    takes = {"jp70": made.take(open_ * 3, 0.15, 1.0), "boden": made.take(open_ * 3, 0.08, 0.6), "short": made.take([45, 45], 0.2, 1.0),
             "silent": {"seconds": 1.0, "hiss": 0.0, "seed": 6, "plucks": []}, "hush": {"seconds": 4.0, "hiss": 0.001, "seed": 9, "plucks": []},
             "loud": {"seconds": 4.0, "hiss": 0.003, "seed": 8, "plucks": [{"at": 1.0, "midi": 45, "amp": 0.4, "decay": 3.0, "dull": 1.0, "stiff": 0.0}]}}
    for name, t in takes.items():
        (SCRATCH / f"{name}.f32").write_bytes(made.play(t).astype("<f4").tobytes())
    other = next(g["id"] for g in guitars.load_all() if g["id"] != "jp70")

    # each step: who listens to what, and what's pressed afterwards
    steps = [("listen", "jp70", "jp70", "reference"), ("listen", other, "boden", "keep level "), ("listen", other, "boden", "keep tone "),
             ("listen", other, "boden", "keep tone Made Up Guitar"), ("listen", other, "short", ""), ("listen", other, "silent", ""),
             ("noise", other, "hush", "gate"), ("noise", other, "loud", "gate"), ("noise", "jp70", "hush", "gate")]
    for verb, gid, take, press in steps:
        name = f"{verb} {gid}, the take '{take}', '{press}'"
        os.environ["GUITARMOOD_CAPTURE_SOURCE"] = env["GUITARMOOD_CAPTURE_SOURCE"] = f"cat {SCRATCH / take}.f32"
        lines, p = blood(env, verb, str(HOMES["blood"]), str(REPO), gid, "512", says=press + "\n" if press else "")
        theirs = []
        run = (cal.Calibration if verb == "listen" else cal.NoiseMeasure)(gid, theirs.append)
        run._run()
        last = theirs[-1]
        mine = [x for x in lines if x["phase"] in ("done", "error")]
        ok(f"{name}: one answer", len(mine) == 1 and mine[0]["phase"] == last["phase"], (lines[-2:], p[-300:], last))
        if len(mine) != 1 or last["phase"] != "done" or mine[0]["phase"] != "done":
            continue
        ok(f"{name}: what it measured", not (d := same(last["result"], mine[0]["result"])), d)
        heard = [[x for x in ls if x["phase"] == "listening"][-1] for ls in (theirs, lines)]
        ok(f"{name}: the last it heard", not (d := same(*heard)), d)
        if not press:
            continue
        guitar = next(g for g in guitars.load_all() if g["id"] == gid)
        after, why = lines[-1], ""
        try:
            if press == "reference":
                gm.save_tone_reference(run.fingerprint)
            elif press == "gate":
                cal.apply_gate(last["result"], guitar)
            else:
                mode, _, new = press[5:].partition(" ")
                guitars.set_active(cal.apply(last["result"], guitar, mode, new or None)["id"])
        except ValueError as e:
            why = str(e)
        want = "refused" if why else {"reference": "referenced", "gate": "gated"}.get(press, "kept")
        ok(f"{name}: {want}", after["phase"] == want and after.get("why", "") == why, (after, why))
        ok(f"{name}: what's saved", not (d := same(saved("python"), saved("blood"))), d)

    # the guitar in the hand, to the rig: one burst
    for gid in (guitars.active_id(), other, "jp70"):
        guitars.set_active(gid)
        for f in (HOMES["python"] / ".config/guitarmood/guitars").iterdir():
            if f.is_file():
                (HOMES["blood"] / ".config/guitarmood/guitars" / f.name).write_bytes(f.read_bytes())
        log.write_text("")
        lines, p = blood(env, "send", str(HOMES["blood"]), str(REPO), "Stand-in rig")
        ok(f"send {gid}: it went out", lines == [{"error": ""}], (lines, p))
        want = " ".join(f"{b:02X}" for cc, v in guitars.input_ccs(guitars.active()) for b in (0xB0, cc, v))
        sent = [x for x in log.read_text().splitlines() if x.startswith("aseqsend")]
        ok(f"send {gid}: the same message", sent == [f"aseqsend -p 131:0 {want}"], (sent, want))
    log.write_text("")
    lines, _ = blood(env, "send", str(HOMES["blood"]), str(REPO), "Nobody")
    ok("no rig: it says so, and nothing goes out", lines[0]["error"] != "" and "aseqsend" not in log.read_text(), lines)
    print(f"{checks} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
