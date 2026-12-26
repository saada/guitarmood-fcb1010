"""The rig's config as export.py writes it, from a new plugin's state and the repo's builders. Runs in the box: no
network, no sign-in or settings file of the owner's in sight."""
import html, json, sys
from pathlib import Path
sys.path[:0] = ["/repo", "/repo/rig-host"]
import tone3000 as t3k, qtractor_rig as qr
t3k.CACHE = Path("/cache"); t3k.BUILD_CACHE = Path("/tmp/builds"); t3k.ECHO_SCALE_CACHE = Path("/tmp/echo.json")
import export
t3k.PRESETS.mkdir(parents=True)
t3k.SETTINGS.write_text('<V name="filterState" val="%s"/>' % html.escape(t3k.juce_b64encode(Path("/t/state").read_bytes())))
rigs = t3k.load_rigs()
first = {s: next(r for r in rigs if r.get("scene") == s) for s in ("heavy", "clean", "harmony") if any(r.get("scene") == s for r in rigs)}
print({k: v["name"] for k, v in first.items()})
t3k.build_presets([r["name"] for r in first.values()], t3k.PRESETS)
t3k.load_rigs = lambda *a, **k: json.loads(json.dumps(list(first.values())))
cfg = export.config(Path("/t/rig"), guitar=[("raw", "x")])
cfg["plugin"] = "/t/T.clap"
Path("/t/rig/full.json").write_text(json.dumps(cfg, indent=1))
cfg.pop("fx", None)
Path("/t/rig/config.json").write_text(json.dumps(cfg, indent=1))
print("downshift", cfg["downshift"], "states", [Path(i["state"]).stat().st_size for i in cfg["instances"]], "tails", [[(t["mix"], t["enabled"]) for t in i["tails"]] for i in cfg["instances"]])
for w in ("front", "bus"): print(w, [(s["label"], s["activated"]) for s in cfg[w]])
print([(i["name"], [s["label"] for s in i["pre"]], [s["label"] for s in i["post"]]) for i in cfg["instances"]])
