import sys,os; sys.path.insert(0,'experiments/d117')
from measure import *; import glob
R=os.path.expanduser('~/Projects/shorts/records/')
seg={'aia-riff':('as-i-am',40,100),'itnog-riff':('in-the-name-of-god',30,66),'itnog-uni1':('in-the-name-of-god',470.6,516.6),'itnog-uni2':('in-the-name-of-god',516.6,554.7),'aia-solo':('as-i-am',324,370.5),'itnog-solo':('in-the-name-of-god',562.2,603.3)}
print('rows',list(BANDS))
for k,(s,a,b) in seg.items():
    for src in ('stem','full'):
        x,r=cut(R+(f'stems/{s}/guitar.flac' if src=='stem' else s+'.mp3'),a,b); f,p=psd(x,r)
        print(f'{k:11}{src}',list(bands(f,p).values()),dynamics(x,r),width(x,r),'flat',flat(x,r))
# tuning of the owner's passes: chroma against the stem's
def chroma(x,r):
    f,p=psd(x,r,32768); s=(f>65)&(f<1000); pc=(12*np.log2(f[s]/440))%12
    h=np.zeros(120); np.add.at(h,(pc*10).round().astype(int)%120,p[s]); return h
P=os.path.expanduser('~/Music/fcb-rig/shorts/passes/')
for d,k in (('as-i-am-solo','aia-solo'),('in-the-name-of-god-unison-part-1','itnog-uni1'),('in-the-name-of-god-unison-part-2','itnog-uni2')):
    s,a,b=seg[k]; x,r=cut(R+f'stems/{s}/guitar.flac',a,b); ref=chroma(x.mean(1),r)
    for q in sorted(glob.glob(P+d+'/*.wav'))[::3]:
        y,r2=cut(q); h=chroma(y[:,0],r2); c=[np.dot(np.roll(h,i),ref)/np.linalg.norm(h)/np.linalg.norm(ref) for i in range(120)]
        b_=np.argsort(c)[::-1][:1]; print(d,os.path.basename(q),'best shift st',[(i/10,round(c[i],2)) for i in b_],'at 0:',round(c[0],2),'at -4:',round(c[80],2))
