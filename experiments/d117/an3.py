import sys,os,glob; sys.path.insert(0,'experiments/d117')
from measure import *
O=os.environ['D117']+'/out/'; R=os.path.expanduser('~/Projects/shorts/records/')
L=lambda n:(lambda x,r:(x[36000:],r))(*cut(O+n+'.wav'))
def fold(x,r):
    f,ps=psd(x.mean(1),r); _,pp=psd(x,r); g=[]
    for c in 100*2**(np.arange(0,38)/6):
        s=(f>=c/2**(1/12))&(f<c*2**(1/12)); g.append(10*np.log10(ps[s].sum()*2/pp[s].sum()))
    return np.array(g)
def lagc(x,r):
    a=x[r:9*r]; n=1<<20; c=np.fft.irfft(np.fft.rfft(a[:,1],n)*np.conj(np.fft.rfft(a[:,0],n))); m=int(.06*r); c=np.r_[c[-m:],c[:m+1]]/np.sqrt((a[:,0]**2).sum()*(a[:,1]**2).sum()); i=np.argmax(abs(c)); return round((i-m)/r*1e3,2),round(float(c[i]),2)
print('ALIGN: lag ms/corr, fold-to-mono min, mean over 200-500 Hz, ripple sd 100-2k')
for n in ('34-ref-git','34-ref-alignoff','36-ref-git','36-ref-alignoff','37-ref-git','37-ref-alignoff','36-ref-align0.5','36-ref-align0.6','36-ref-align0.75','36-ref-align1.0'):
    x,r=L(n); g=fold(x,r); print(n.ljust(20),lagc(x,r),g.min().round(1),g[6:15].mean().round(1),g[:27].std().round(1),np.round(g[:27],0).astype(int).tolist())
print('LATENCY of blank chain, bursts (ms), and level')
for n in ('36-burst-blank-p0','36-burst-blank-p-4'):
    x,r=L(n); d,_=cut(os.environ['D117']+'/di/burst.wav'); out=[]
    for i in range(1,15):
        s=i*r//2; e=np.convolve(np.abs(x[s-480:s+r//4,0]),np.ones(48)/48,'same'); e0=np.convolve(np.abs(d[s-480:s+r//4,0]),np.ones(48)/48,'same')
        cen=lambda e:(np.arange(len(e))*e**2).sum()/(e**2).sum()/r*1e3
        out.append(round(cen(e)-cen(e0),1))
    print(n,out)
print('PITCH -4 vs real C: harmonic purity, energy off the harmonic grid (dB)')
def off(n,f0,ch=0):
    x,r=L(n); y=x[int(.7*r):int(2.7*r),ch]; N=1<<18; X=abs(np.fft.rfft(y*np.blackman(len(y)),N))**2; f=np.fft.rfftfreq(N,1/r); s=(f>40)&(f<6000); k=f/f0; near=abs(k-np.round(k))*f0<4
    return round(10*np.log10(X[s&~near].sum()/X[s].sum()),1)
c=82.41*2**(-4/12)
for n,f in (('36-e2-blank-p0',82.41),('36-e2-blank-p-4',c),('36-chord-blank-p0',82.41/2),('36-chord-blank-p-4',c/2),('36-e2-p-4',c),('36-c2-p0',65.41),('36-chord-p-4',c/2),('36-cchord-p0',65.41/2)): print(n,off(n,f))
x,r=L('36-e2-p-4'); y,_=L('36-c2-p0'); print('bands shifted',bands(*psd(x[24000:],r))); print('bands real C ',bands(*psd(y[24000:],r)))
print('GATE: share of time output is >6 dB down vs no gate, while DI > -54 dBFS (50ms) ; and first 30ms after attack')
def e50(x,n=2400): x=x if x.ndim>1 else x[:,None]; return 10*np.log10((x[:len(x)//n*n].reshape(-1,n,x.shape[1])**2).mean((1,2))+1e-12)
for d,a,b in (('soloq','36-soloq-p-4-m8.7','36-soloq-p-4-m8.7-nogate'),('uni1','36-uni1-p-4-m8.7','36-uni1-p-4-m8.7-nogate'),('uni1','36-uni1-p-4-m8.7','36-uni1-p-4-m8.7-nogates'),('boden','36-boden-p-4-m8.7','36-boden-p-4-m8.7-nogate')):
    di,_=cut(O+f'../di/{d}.wav') if d!='boden' else cut(os.path.expanduser('~/Music/fcb-rig/audition/d45-boden-voice2-played.wav'))
    A,B,Dd=e50(L(a)[0]),e50(L(b)[0]),e50(di); m=min(map(len,(A,B,Dd))); df=A[:m]-B[:m]; on=Dd[:m]>-54
    print(d,b,'playing frames',round(on.mean()*100),'% ; ducked >6 dB while playing',round((df[on]<-6).mean()*100,1),'% ; median diff',round(np.median(df[on]),2),'; ducked while quiet',round((df[~on]<-6).mean()*100,1) if (~on).any() else '-')
print('THD of cleans, 220 Hz sine at DI peak dBFS')
for s in ('33','35'):
    o=[]
    for db in (-24,-18,-12,-6,0):
        x,r=L(f'{s}-sine{db}-thd'); y=x[r:2*r+r//2,0]; X=abs(np.fft.rfft(y*np.hanning(len(y))))**2; f=np.fft.rfftfreq(len(y),1/r); g=lambda c,w=12:X[abs(f-c)<w].sum(); o.append((db,round(10*np.log10(sum(g(220*k) for k in range(2,20))/g(220)),1)))
    print(s,o)
print('SCREEN err vs record, same notes (solo/uni1): 100-6.3k and 200-5k, d by band')
def rt(s,a,b): return third(*psd(*cut(R+f'stems/{s}/guitar.flac',a,b)))
rf={'solo':rt('as-i-am',324,360),'uni1':rt('in-the-name-of-god',470.6,509.8)}; res={}
for f in glob.glob(O+'36-*-scr-*.wav'):
    n=os.path.basename(f)[:-4]; _,d,_,k=n.split('-',3); x,r=cut(f); t=third(*psd(x[36000:,:1],r)); res.setdefault(k,{})[d]=(err(t,rf[d])[0],err(t,rf[d],200,5000))
for k,v in sorted(res.items(),key=lambda kv:sum(kv[1][d][1][0] for d in kv[1])): print(k.ljust(22),{d:(round(v[d][0],2),round(v[d][1][0],2)) for d in v},'uni1 250..5k',np.round(v['uni1'][1][1][7:21],1).tolist() if 'uni1' in v else '')
