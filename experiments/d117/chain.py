# /// script
# requires-python = ">=3.10"
# dependencies = ["pedalboard>=0.9.26", "numpy", "soundfile", "alsa-midi>=1.0.4"]
# ///
"""D117's bench: render a preset through the whole rig (front, TONE3000, tails, High Cut, bus) with
`rigd render`, offline, from a config built in a scratch folder. Reads the live files, writes none.

render(stem, di, cells={tone.csv column: value}, ...) -> stereo float array at 48 kHz (0.75 s lead removed).
Refuses to run, and stops its own renders, while the owner's rig (`rigd run`, qtractor) is up."""
import copy, hashlib, json, os, subprocess, sys, time
from pathlib import Path
import numpy as np, soundfile as sf

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
S = Path(os.environ["D117"])  # scratch
import tone3000 as t3k, rigsim, qtractor_rig as qr  # noqa: E402
RIGD = Path.home() / "Projects/fcb1010-biasfx2/.claude/worktrees/linux-wine-support/rig-host/target/release/rigd"
LIVE = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text())
SHEET = {"git": (REPO / "rigs/tone.csv").read_text(),
         "owner": (Path.home() / "Projects/fcb1010-biasfx2/.claude/worktrees/linux-wine-support/rigs/tone.csv").read_text()}
FM = Path.home() / "Music/fcb-rig"


def live():
    return subprocess.run(["pgrep", "-f", r"^[^ ]*rigd run|^[^ ]*qtractor( |$)"], capture_output=True).returncode == 0


def rig_of(stem, sheet="git", cells=None, edit=None):
    text = SHEET[sheet].splitlines()
    cols = text[0].split(",")
    for i, l in enumerate(text):
        if l.split(",")[0] == stem:
            row = l.split(",")
            for k, v in (cells or {}).items():
                row[cols.index(k)] = "" if v is None else str(v)
            text[i] = ",".join(row)
    p = S / f"sheet-{os.getpid()}.csv"; p.write_text("\n".join(text) + "\n")
    r = copy.deepcopy(next(r for r in t3k.load_rigs(t3k.tone_sheet(p)) if t3k.rig_stem(r) == stem))
    if edit: edit(r)
    return r


def render(stem, di, tag, sheet="git", cells=None, edit=None, match=0.0, eq=None, gate=True, whammy=True, hicut=None, bus=True, front=True, lead=False, params=None, keep=True):
    out = S / "out" / f"{tag}.wav"; out.parent.mkdir(exist_ok=True)
    if keep and out.exists():
        return sf.read(out)[0][36000:]
    r = rig_of(stem, sheet, cells, edit)
    if lead:
        for side in ("left", "right"):
            for b in r.get(side, []):
                if b.get("role") in ("boost", "echo") and b["type"] != "insert": b["enabled"] = True
    if params: r["params"] = r.get("params", {}) | params; r["tone_params"] = r.get("tone_params", {}) | params
    stages = []
    blob = rigsim.state_for(r, rigsim.base_state(), stages)
    w = S / "cfg" / tag; w.mkdir(parents=True, exist_ok=True)
    (w / "s.t3kb").write_bytes(blob)
    name = "clean" if r.get("instance") == "clean" else "heavy"
    cfg = copy.deepcopy(LIVE)
    inst = next(i for i in cfg["instances"] if i["name"] == name)
    inst["state"] = str(w / "s.t3kb"); inst["tails"] = []
    for i, st in enumerate(stages):
        f = w / f"tail{i}.wav"; f.write_bytes(qr.tail_wav(st))
        inst["tails"].append({"file": str(f), "mix": st["mix"], "enabled": True})
    for p in inst["post"]:
        if "High Cut" in p["label"]: p["params"]["23"] = float(hicut or qr.hicut_hz(qr.hicut_cc(r["daw"]["hicut_hz"])))
        if p["label"] == "Clean Chorus":
            c = r.get("chorus", {}); p["params"].update({"13": c.get("rate_hz", .6), "21": c.get("depth_ms", 4.), "47": 100 * c.get("mix", .5)})
    for p in cfg["front"]:
        if p["label"] == "Guitar Match":
            p["params"]["3"] = float(match)
            for port, g in zip(("15", "19", "23", "27", "31", "35"), eq or [0] * 6): p["params"][port] = float(g)
        if p["label"] == "Guitar Gate": p["activated"] = gate
        if p["label"] == "Whammy": p["activated"] = whammy
    if not front: cfg["front"] = []
    if not bus: cfg["bus"] = [p for p in cfg["bus"] if p["label"] == "Volume"]
    (w / "config.json").write_text(json.dumps(cfg))
    env = os.environ | {"HOME": str(S / "home"), "XDG_CONFIG_HOME": str(S / "home/.config"),
                        "LV2_PATH": f"{Path.home()}/.lv2:/usr/lib/lv2:/usr/local/lib/lv2"}
    if live(): raise SystemError("LIVE: stopped")
    p = subprocess.Popen(["nice", "-n", "19", str(RIGD), "render", str(w / "config.json"), name, str(di), str(out)], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    while p.poll() is None:
        time.sleep(0.5)
        if live(): p.kill(); p.wait(); out.unlink(missing_ok=True); raise SystemError("LIVE: render stopped")
    text = p.stdout.read().decode(errors="replace")
    if p.returncode or not out.exists(): raise RuntimeError(text[-1500:])
    print(tag, text.strip().splitlines()[-1].split("(")[-1], flush=True)
    return sf.read(out)[0][36000:]
