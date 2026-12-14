import sys, math, numpy as np
from guitarmood import tuner
def rd(p, ch=0):
    raw=open(p,'rb').read(); i=raw.find(b'data')
    nch=int.from_bytes(raw[22:24],'little'); fmt=int.from_bytes(raw[20:22],'little'); bits=int.from_bytes(raw[34:36],'little')
    body=raw[i+8:]
    x=np.frombuffer(body[:len(body)//(bits//8)*(bits//8)], '<f4' if bits==32 and fmt in (3,65534) else '<i2' if bits==16 else '<i4').astype(float)
    if bits==16: x/=32768
    return x[ch::nch]
def track(x):
    return [h for h,l in tuner.Estimator().feed(x)]
a=rd(sys.argv[1]); b=rd(sys.argv[2])
off=int(sys.argv[3]) if len(sys.argv)>3 else 0
if off>0: a=np.concatenate([np.zeros(off),a])
ta,tb=track(a),track(b)
c=np.array([1200*math.log2(tb[i]/ta[i]) for i in range(min(len(ta),len(tb))) if ta[i]>0 and tb[i]>0])
c=c[np.abs(c)<300]
print(f"{sys.argv[2].split('/')[-1]} vs {sys.argv[1].split('/')[-1]}: median {np.median(c):+.1f} c  p10 {np.percentile(c,10):+.1f} p90 {np.percentile(c,90):+.1f}  n={len(c)}")
