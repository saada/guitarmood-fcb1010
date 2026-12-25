import sys,os; sys.path.insert(0,'experiments/d117')
import chain as c, soundfile as sf, copy
from measure import *
from multiprocessing import Pool
W=c.S/'di'; D={k:W/f'{k}.wav' for k in('solo','soloq','uni1','palm')}|{'ref':c.FM/'di-ref.wav','boden':c.FM/'audition/d45-boden-voice2-played.wav'}
r=48000; t=np.arange(4*r)/r
def pl(f,d=1.2): return sum(np.sin(2*np.pi*f*k*t+k)*np.exp(-t*(d+.25*k))/k for k in range(1,25) if f*k<9000)
def save(n,x): x=x/abs(x).max()*.3; sf.write(W/f'{n}.wav',x.astype('float32'),r,subtype='FLOAT'); D[n]=W/f'{n}.wav'
save('e2',np.r_[np.zeros(r//2),pl(82.41)]); save('chord',np.r_[np.zeros(r//2),pl(82.41)+pl(123.47)+pl(164.81)]); save('c2',np.r_[np.zeros(r//2),pl(65.41)]); save('cchord',np.r_[np.zeros(r//2),pl(65.41)+pl(98.)+pl(130.81)])
b=np.zeros(8*r); 
for i in range(1,15): b[i*r//2:i*r//2+960]=np.random.default_rng(i).normal(size=960)*np.hanning(960)
save('burst',b)
for db in (-24,-18,-12,-6,0): x=10**(db/20)*np.sin(2*np.pi*220*np.arange(3*r)/r); sf.write(W/f'sine{db}.wav',x.astype('float32'),r,subtype='FLOAT'); D[f'sine{db}']=W/f'sine{db}.wav'
pk=np.zeros(12*r)
for i in range(30):
    y=np.r_[pl([82.41,110,146.8,196,246.9][i%5],4)[:int(.3*r)]*np.linspace(1,0,int(.3*r))]; y[:96]+=np.random.default_rng(i).normal(size=96)*2; pk[int((.5+i*.35)*r):int((.5+i*.35)*r)+len(y)]+=y
save('plk',pk)
def blank(rig):
    for s in('left','right'):
        if rig.get(s): rig[s]=[{'role':b['role'],'type':'insert'} for b in rig[s]]
def only(amp,ir,eq=None,drive=True):
    def f(rig):
        rig.pop('right',None); rig.pop('split_after',None)
        for b in rig['left']:
            if b['role']=='amp': b.update(tone_id=amp[0],model_id=amp[1]); b.pop('out_db',None)
            if b['role']=='cab':
                b.pop('out_db',None); b.pop('eq',None)
                if ir is None: blk={'role':'cab','type':'insert'}; b.clear(); b.update(blk)
                else: b.update(tone_id=ir[0],model_id=ir[1]); 
                if ir and eq: b['eq']=eq
            if b['role']=='drive' and not drive: b.clear(); b.update({'role':'drive','type':'insert'})
    return f
T='36-train-of-thought'; I='34-images-and-words'; O='37-octavarium'; J=[]
for d in ('e2','chord','burst','plk'):
    for p in (0,-4): J.append((T,d,f'blank-p{p}',dict(cells={'pitch_st':p},edit=blank,gate=False)))
J+=[(T,'c2','p0',{}),(T,'e2','p-4',dict(cells={'pitch_st':-4})),(T,'cchord','p0',{}),(T,'chord','p-4',dict(cells={'pitch_st':-4}))]
for s in (T,I,O): J.append((s,'ref','alignoff',dict(params={'alignEnabled':0.,'alignWobbleEnabled':0.})))
for o in (.5,.6,.75,1.): J.append((T,'ref',f'align{o}',dict(params={'alignOffset':o})))
for d in ('soloq','uni1','boden'): J.append((T,d,'p-4-m8.7-nogate',dict(cells={'pitch_st':-4},match=8.7,gate=False)))
J.append((T,'boden','p-4-m8.7',dict(cells={'pitch_st':-4},match=8.7)))
J.append((T,'uni1','p-4-m8.7-nogates',dict(cells={'pitch_st':-4},match=8.7,gate=False,params={'gateEnabled':0.})))
for s in ('33-iw-clean','35-tot-clean'):
    for db in (-24,-18,-12,-6,0): J.append((s,f'sine{db}','thd',dict(gate=False,cells={'echo_mix':0},params={'gateEnabled':0.})))
IR={'v30':(45023,239354),'rect6271':(6271,53740),'rect76124':(76124,666524),'pj1':(27115,118056)}
A={'rkRH':(81984,703393),'rkRHot':(81984,703394),'rkOH':(81984,703374),'rkOmod':(81984,703375),'rkRvint':(81984,703396),'c+tight':(2561,419235),'c+phat':(2561,419236),'c+cream':(2561,419237),'c+head':(84157,717126),'dr2025':(45026,382708),'mkV4':(57410,384922)}
for a,v in A.items():
    for i in ('v30',) if a not in('rkRH','c+head') else IR:
        for d in('solo','uni1'): J.append((T,d,f'scr-{a}-{i}',dict(cells={'pitch_st':-4,'tight_db':None},match=0 if d=='solo' else 5,edit=only(v,IR[i]))))
for d in('solo','uni1'):
    J.append((T,d,'scr-rkRH-v30-nots9',dict(cells={'pitch_st':-4,'tight_db':None},edit=only(A['rkRH'],IR['v30'],drive=False))))
    J.append((T,d,'scr-mkIVfull-none',dict(cells={'pitch_st':-4,'tight_db':None},edit=only((28935,380278),None))))
def go(j):
    s,d,v,k=j
    try: c.render(s,D[d],f'{s[:2]}-{d}-{v}',**k)
    except Exception as e: print('FAIL',s,d,v,repr(e)[-600:],flush=True)
def gi(i): return go(J[i])
if __name__=='__main__':
    with Pool(3) as p: p.map(gi,range(len(J)),chunksize=1)
    print('ALLDONE',len(J))
