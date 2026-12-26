import sys; sys.path.insert(0,'experiments/d117')
import chain as c
from multiprocessing import Pool
ST=['33-iw-clean','34-images-and-words','35-tot-clean','36-train-of-thought','37-octavarium']; J=[]
def nochorus(r): r['chorus']={'mix':0.0,'rate_hz':.6,'depth_ms':3.0}
for s in ST:
    e=dict(edit=nochorus) if s[:2] in('33','35') else {}
    J.append((s,'now',e))
    J.append((s,'off50',e|dict(params={'alignOffset':.5})))
    J.append((s,'off50nowob',e|dict(params={'alignOffset':.5,'alignWobbleEnabled':0.})))
    J.append((s,'alignoffX',e|dict(params={'alignEnabled':0.,'alignWobbleEnabled':0.})))
    J.append((s,'bal50',e|dict(params={'outputBalance':.5})))
    J.append((s,'bal50alignoff',e|dict(params={'outputBalance':.5,'alignEnabled':0.,'alignWobbleEnabled':0.})))
def go(j):
    s,v,k=j
    try: c.render(s,c.FM/'di-ref.wav',f'{s[:2]}-ref-X{v}',**k)
    except Exception as e: print('FAIL',s,v,repr(e)[-600:],flush=True)
if __name__=='__main__':
    with Pool(3) as p: p.map(go,J,chunksize=1)
    print('ALLDONE')
