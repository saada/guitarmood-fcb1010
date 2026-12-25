import sys; sys.path.insert(0,'experiments/d117')
import chain as c
from multiprocessing import Pool
off={'alignEnabled':0.,'alignWobbleEnabled':0.}; J=[]
for s in ('34-images-and-words','36-train-of-thought','37-octavarium'):
    J.append((s,'ref','Yinv',dict(params=off|{'chainInvertRight':1.}))); J.append((s,'ref','Yinvnow',dict(params={'chainInvertRight':1.})))
    J.append((s,'ref','Y12ms',dict(params={'alignOffset':.75}|({'chainInvertRight':1.} if s[:2]=='34' else {}))))
J.append(('36-train-of-thought','solo','Ylead0',dict(cells={'pitch_st':-4},match=0,lead=True,params=off)))
def go(j):
    s,d,v,k=j
    try: c.render(s,c.FM/'di-ref.wav' if d=='ref' else c.S/f'di/{d}.wav',f'{s[:2]}-{d}-{v}',**k)
    except Exception as e: print('FAIL',s,v,repr(e)[-600:],flush=True)
if __name__=='__main__':
    with Pool(3) as p: p.map(go,J,chunksize=1)
