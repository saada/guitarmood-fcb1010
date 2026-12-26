import sys,os; sys.path.insert(0,'experiments/d117')
from measure import *; import glob
O=os.environ['D117']+'/out/'; R=os.path.expanduser('~/Projects/shorts/records/')
def ref(s,a,b,stem=True):
    x,r=cut(R+(f'stems/{s}/guitar.flac' if stem else s+'.mp3'),a,b); return x,r,third(*psd(x,r))
refs={'solo':ref('as-i-am',324,360),'uni1':ref('in-the-name-of-god',470.6,509.8),'ref':ref('as-i-am',40,100)}; refs['soloq']=refs['solo']
print(' '*34,'lufs-ish',list(BANDS),'err(100-6.3k) crest p95-50 flat width all/low')
for k,(x,r,t) in refs.items(): print('REC',k.ljust(29),list(bands(*psd(x,r)).values()),dynamics(x,r),flat(x,r),width(x,r)['all'],width(x,r)['low'])
for f in sorted(glob.glob(O+'*.wav')):
    x,r=cut(f); x=x[36000:]; n=os.path.basename(f)[:-4]
    if n.startswith('test'): continue
    d=n.split('-')[1]; t=third(*psd(x,r)); e=err(t,refs[d][2])[0] if d in refs else 0
    w=width(x,r)
    print(n.ljust(34),round(20*np.log10(np.sqrt((x**2).mean())),1),list(bands(*psd(x,r)).values()),round(e,2),list(map(float,dynamics(x,r).values())),float(flat(x,r)),tuple(map(float,w['all'])),tuple(map(float,w['low'])))
