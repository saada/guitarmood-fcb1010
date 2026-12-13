"""T3KB states -> Carla/JUCE VST3 chunks: b"VC2!" + LE length + <VST3PluginState><IComponent>size.juce-b64</...>."""
import base64, struct, sys
import numpy as np
B64 = ".ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+"
def juce_b64encode(data):
    a = np.frombuffer(data + bytes(-len(data) % 3), np.uint8).reshape(-1, 3).astype(np.uint32)
    w = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
    v = np.stack([(w >> s) & 63 for s in (0, 6, 12, 18)], axis=1).ravel()
    n = (len(data) * 8 + 5) // 6
    lut = np.frombuffer(B64.encode(), np.uint8)
    return f"{len(data)}." + lut[v[:n]].tobytes().decode()
out = sys.argv[1]
for scene in ("heavy", "clean", "harmony"):
    raw = base64.b64decode(open(f"{out}/{scene}.b64").read())
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n\n<VST3PluginState><IComponent>' + juce_b64encode(raw)
           + "</IComponent></VST3PluginState>").encode()
    open(f"{out}/{scene}.chunk.b64", "w").write(base64.b64encode(b"VC2!" + struct.pack("<I", len(xml)) + xml + b"\0").decode())
    print(scene, len(raw))
