"""Two renders, sample by sample: compare.py A B (a WAV from rigd, or raw floats from Blood)."""
import sys, math, numpy as np
def f(p):
    w=open(p,"rb").read(); return np.frombuffer(w[w.index(b"data")+8:],"<f4") if p.endswith(".wav") else np.frombuffer(w,"<f4")
a=f(sys.argv[1]); b=f(sys.argv[2])
if len(a)!=len(b): sys.exit(f"LENGTH {len(a)} {len(b)}")
bad=np.nonzero(a.view("<u4")!=b.view("<u4"))[0]; d=np.abs(a.astype(float)-b); m=d.max()
print(f"{len(a)} samples, {len(bad)} differ, first {bad[0]/96000-.75 if len(bad) else '-'} s, most {20*math.log10(m) if m else float('-inf'):.1f} dBFS at {d.argmax()/96000-.75:.2f} s, peak {np.abs(a).max():.2f}")
