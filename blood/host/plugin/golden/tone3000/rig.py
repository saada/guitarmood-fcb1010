"""The rig's config as export.py writes it, from a new plugin's state and the repo's builders. Runs in the box: no
network, no sign-in or settings file of the owner's in sight. Seven presets, renumbered: PC 0-4 are the first five
amps with effects that need no local file, 5 the first clean one, 6 its harmony. PC 2's file is made to move TONE3000's own
shifter by -3 when it loads, which the rig must undo."""
import html, json, sys
from pathlib import Path
sys.path[:0] = ["/repo", "/repo/rig-host"]
import tone3000 as t3k, qtractor_rig as qr
t3k.CACHE = Path("/cache"); t3k.BUILD_CACHE = Path("/tmp/builds"); t3k.ECHO_SCALE_CACHE = Path("/tmp/echo.json")
import export
t3k.PRESETS.mkdir(parents=True)
t3k.SETTINGS.write_text('<V name="filterState" val="%s"/>' % html.escape(t3k.juce_b64encode(Path("/t/state").read_bytes())))
every = t3k.load_rigs()

def pick(scene, n):
    out = []
    for r in every:
        if r.get("scene") != scene or "fx" not in r and scene != "harmony" or len(out) == n:
            continue
        try:
            t3k.build_preset(r), export.fx_section([r])
            out.append(r)
        except Exception:  # noqa: BLE001 - a local file that isn't in the box
            pass
    return out

rigs = pick("heavy", 1) + pick(None, 4) + pick("clean", 1) + pick("harmony", 1)
order = []
for pc, r in enumerate(rigs):
    r["pc"] = pc
    node = t3k.build_preset(r)
    if pc == 2:
        have = {q.get("id"): q for q in node.child("Params").children}
        for k, v in (("pitchEnabled", 1.0), ("pitchSemitones", -3.0)):
            if k in have: have[k].set("value", v)
            else: node.child("Params").children.append(t3k.Node(node.child("Params").children[0].type).set("id", k).set("value", v))
    (t3k.PRESETS / f"{t3k.preset_id(r['name'])}.t3kpreset").write_bytes(t3k.dump_preset(node))
    order.append(f"user:{t3k.preset_id(r['name'])}")
(t3k.PRESETS / "order.json").write_text(json.dumps(order))
print([(r["pc"], r["name"]) for r in rigs])
t3k.load_rigs = lambda *a, **k: json.loads(json.dumps(rigs))
cfg = export.config(Path("/t/rig"), guitar=[("raw", "x")])
cfg["plugin"] = "/t/T.clap"
cfg["downshift"] = "rigd"
def save(name, c): Path(f"/t/rig/{name}.json").write_text(json.dumps(c, indent=1))
for i in cfg["instances"]:
    save(i["name"], cfg | {"instances": [i]})
    save("bare-" + i["name"], {k: v for k, v in cfg.items() if k != "fx"} | {"instances": [i], "bus": []})
save("bare", {k: v for k, v in cfg.items() if k != "fx"} | {"bus": []})
save("all", cfg)
print("effects", [sorted(k for k in p if k not in ("pc", "name")) for p in cfg["fx"]["presets"]], "rooms", len(cfg["fx"]["irs"]))
