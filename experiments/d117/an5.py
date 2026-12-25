import os; exec(open(os.environ['D117']+'/an3.py').read().split("print('ALIGN")[0])
for v in ('Yinv','Yinvnow','Y12ms'):
    for s in('34','36','37'):
        x,r=L(f'{s}-ref-{v}'); g=fold(x,r); print(s,v,lagc(x,r),'min',g.min().round(1),'200-500 mean',g[6:15].mean().round(1),'mean',g.mean().round(1),np.round(g[:27],0).astype(int).tolist())
for n in ('36-solo-lead-p-4-m0','36-solo-Ylead0'): x,r=L(n); print(n,lagc(x,r),fold(x,r).min().round(1),width(x,r)['all'])
d,_=cut(os.environ['D117']+'/di/plk.wav'); r=48000
on=lambda y,i:(lambda s:(lambda e:int(np.argmax(e>.5*e.max())))(np.convolve(np.abs(np.diff(y[s-240:s+int(.12*r)],prepend=0)),np.ones(48)/48,'same')))(int((.5+i*.35)*r))
for p in ('p0','p-4'):
    x,_=L(f'36-plk-blank-{p}'); q=[(on(x[:,0],i)-on(d[:,0],i))/48 for i in range(30)]; print('pluck latency ms',p,'median',np.median(q).round(1),'min',min(q),'max',np.max(q).round(1),'sd',np.std(q).round(1))
print('LOW-END: 60-250 Hz envelope, 20 ms: p95-p10, p95-p50 dB, and share')
def low(x,r):
    f=np.fft.rfftfreq(len(x),1/r); o=0
    for c in range(x.shape[1]): X=np.fft.rfft(x[:,c]); X[(f<60)|(f>250)]=0; o=o+np.fft.irfft(X,len(x))**2
    n=int(.02*r); e=10*np.log10(o[:len(o)//n*n].reshape(-1,n).mean(1)+1e-12); return [round(float(np.percentile(e,95)-np.percentile(e,q)),1) for q in (50,25,10)]
for k,(s,a,b) in {'REC aia riff':('as-i-am',40,100),'REC itnog riff':('in-the-name-of-god',30,66),'REC uni1':('in-the-name-of-god',470.6,509.8)}.items(): print(k,low(*cut(R+f'stems/{s}/guitar.flac',a,b)))
for n in ('36-ref-git','36-palm-git','36-uni1-p-4-m8.7','34-uni1-p-4-m8.7','37-uni1-p-4-m8.7','34-ref-git','37-ref-git'): print(n,low(*L(n)))
