import sys,math
import numpy as np
S=sys.argv[1]
for n in ("heavy","clean","harmony"):
    w=open(f"{S}/{sys.argv[2]}-{n}.wav","rb").read(); i=w.index(b"data"); a=np.frombuffer(w[i+8:],"<f4"); b=np.fromfile(f"{S}/{sys.argv[3]}.{n}","<f4")
    if len(a)!=len(b): print(n,"LENGTH",len(a),len(b)); continue
    bad=np.nonzero(a.view("<u4")!=b.view("<u4"))[0]; d=np.abs(a.astype(float)-b).max()
    print(n,len(a),"different",len(bad),"first s",bad[0]/96000-.75 if len(bad) else "-","max diff dBFS",20*math.log10(d) if d else "-inf","peak",round(float(np.abs(a).max()),3))
