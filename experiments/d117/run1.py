import sys,os; sys.path.insert(0,'experiments/d117')
import chain as c, soundfile as sf
from measure import *
from multiprocessing import Pool
P=c.FM/'shorts/passes'
D={}
def mk(name,path,a,b):
    o=c.S/'di'/f'{name}.wav'; o.parent.mkdir(exist_ok=True)
    x,r=cut(path,a,b); assert r==48000; sf.write(o,x[:,0],r,subtype='FLOAT'); return o
D['solo']=mk('solo',P/'as-i-am-solo/20261219-125316.wav',3.7,40)
D['soloq']=mk('soloq',P/'as-i-am-solo/20261219-125637.wav',3.7,40)
D['uni1']=mk('uni1',P/'in-the-name-of-god-unison-part-1/20261219-115302.wav',5.8,45)
D['ref']=c.FM/'di-ref.wav'; D['palm']=mk('palm',c.FM/'di-palm-b.wav',0,29.9); D['boden']=c.FM/'audition/d45-boden-voice2-played.wav'
T='36-train-of-thought'; ST=['33-iw-clean','34-images-and-words','35-tot-clean','36-train-of-thought','37-octavarium']
J=[]
for s in ST:
    for d in ('ref','palm'): J.append((s,d,'git',dict()))
    J.append((s,'boden','git',dict(match=8.7)))
    J.append((s,'ref','owner',dict(sheet='owner')))
for d in ('solo','soloq','uni1','ref'):
    for m in ((0,) if d=='ref' else (0,3.1,8.7)):
        for p in (0,-4): J.append((T,d,f'p{p}-m{m}',dict(cells={'pitch_st':p} ,match=m)))
for d in ('solo','soloq'): 
    for m in (0,8.7): J.append((T,d,f'lead-p-4-m{m}',dict(cells={'pitch_st':-4},match=m,lead=True)))
for s in ('34-images-and-words','37-octavarium'):
    for p in (0,-4): J.append((s,'uni1',f'p{p}-m8.7',dict(cells={'pitch_st':p},match=8.7)))
# ablations on JP70 ref
J+=[(T,'ref','nogate',dict(gate=False)),(T,'ref','nofront',dict(front=False)),(T,'ref','nobus',dict(bus=False)),(T,'ref','hc15k',dict(hicut=14960)),(T,'ref','hc24k',dict(hicut=23999)),
 (T,'ref','again',{}),(T,'ref','t3kgateoff',dict(params={'gateEnabled':0.})),(T,'ref','alignoff',dict(params={'alignEnabled':0.,'alignWobbleEnabled':0.}))]
def go(j):
    s,d,v,k=j
    try: c.render(s,D[d],f'{s[:2]}-{d}-{v}',**k)
    except Exception as e: print('FAIL',s,d,v,repr(e)[:400],flush=True)
if __name__=='__main__':
    with Pool(3) as p: p.map(go,J,chunksize=1)
