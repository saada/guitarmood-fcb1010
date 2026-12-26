"""D122: CPU of each engine alone at -4 (fat1 at -2), best of three runs of 20 s of di-ref. D122=SCRATCH python cpu.py HERE"""
import sys,csv; sys.path.insert(0,sys.argv[1])
import bench as b
x=b.sf.read(b.DI/"di-ref.wav",always_2d=True)[0][:int(20*b.R),0].astype("f4")
w=csv.writer(open("cpu.csv","w",newline=""),lineterminator="\n"); w.writerow(["engine","median us","p99 us","% of a 512 cycle at the median"])
for k,run in b.ENGINES.items():
    if k=="none": continue
    st=-2 if "fat1" in k else -4
    r=[run(x,st)[1:] for _ in range(3)]
    m,p=min(a[0] for a in r),min(a[1] for a in r); w.writerow([k,round(m,1),round(p,1),round(m/106.67,2)]); print(k,round(m,1),round(p,1),flush=True)
