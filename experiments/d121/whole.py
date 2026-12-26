"""The whole rig as `up` would write it, into a scratch folder: every preset built, rigd's config exported and
checked, the effects section's cost, and the Qtractor fallback's session. Touches nothing live.  whole.py OUT"""
import json, os, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "rig-host")]
import qtractor_rig as qr, tone3000 as t3k, export  # noqa: E402,E401

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
qr.SESSION_DIR, qr.TAILS_DIR, qr.TAILS_MAP, t3k.PRESETS = out, out / "tails", out / "tails/tails.json", out / "presets"
t3k.PRESETS.mkdir(exist_ok=True)
t3k.build_presets([r["name"] for r in t3k.load_rigs()], t3k.PRESETS)
cfg = export.config(out / "rigd", ["system:capture_1"])
print("tails left in the DAW:", {i["name"]: len(i["tails"]) for i in cfg["instances"]} if cfg else "")
path = out / "rigd/config.json"
if not path.exists(): path.write_text(json.dumps(cfg, indent=1))
rigd = os.environ["RIGD"]
print(subprocess.run([rigd, "fx", "check", str(path)], capture_output=True, text=True))
binds = [(p["label"], b["cc"]) for p in [*cfg["front"], *(p for i in cfg["instances"] for p in i["pre"] + i["post"])] for b in p["bindings"] if b["cc"] in qr.EFFECT_STATE.values()]
print("state bindings:", binds, "harmony:", cfg["ccs"].get("harmony_state"))
qr.check_presets_match_tails()
root = ET.fromstring(qr.session_xml({}))
print("Qtractor session:", len(root.findall(".//track")), "tracks,", len(root.findall(".//plugin")), "plugins, zeroconvolv:", sum("zeroconvolv" in (p.findtext("filename") or "") for p in root.iter("plugin")))
if "bench" in sys.argv: print(subprocess.run([rigd, "fx", "bench", str(path)], capture_output=True, text=True).stdout)
