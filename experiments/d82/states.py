import base64, sys
sys.path.insert(0, sys.argv[1])
import qtractor_rig as qr, tone3000 as t3k
out = sys.argv[2]
for scene in ("heavy", "clean", "harmony"):
    s = qr.tone3000_state([], scene)
    rig = next((r for r in t3k.load_rigs() if r.get("scene") == scene), None)
    open(f"{out}/{scene}.b64", "w").write(base64.b64encode(s).decode())
    print(scene, rig and rig["name"], len(s), "bytes")
