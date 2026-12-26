import sys,os; sys.path.insert(0,'experiments/d117')
from measure import *
O=os.environ['D117']+'/out/'; R=os.path.expanduser('~/Projects/shorts/records/')
L=lambda n:(lambda x,r:(x[36000:],r))(*cut(O+n+'.wav'))
def rt(s,a,b): return third(*psd(*cut(R+f'stems/{s}/guitar.flac',a,b)))
print('thirds',C)
for n,rf in (('36-uni1-p-4-m8.7',('in-the-name-of-god',470.6,509.8)),('36-solo-p-4-m8.7',('as-i-am',324,360)),('36-solo-lead-p-4-m8.7',('as-i-am',324,360)),('37-uni1-p-4-m8.7',('in-the-name-of-god',470.6,509.8)),('34-uni1-p-4-m8.7',('in-the-name-of-god',470.6,509.8))):
    print(n,np.round(err(third(*psd(*L(n))),rt(*rf))[1],1).tolist())
print('L-R delay by window (ms, + = right late), peak corr')
for n in ('36-ref-git','36-solo-lead-p-4-m8.7','37-ref-git','34-ref-git','36-ref-alignoff'):
    x,r=L(n); o=[]
    for t in range(1,min(14,len(x)//r-1)):
        a=x[t*r:t*r+r]; n2=1<<17; c=np.fft.irfft(np.fft.rfft(a[:,1],n2)*np.conj(np.fft.rfft(a[:,0],n2))); m=int(.04*r); c=np.r_[c[-m:],c[:m+1]]/np.sqrt((a[:,0]**2).sum()*(a[:,1]**2).sum()); i=np.argmax(abs(c)); o.append((round((i-m)/r*1e3,1),round(float(c[i]),2)))
    print(n,o)
    f,ps=psd(x.mean(1),r); _,pp=psd(x,r); mono=third(f,ps*0+ps); 
    g=np.array([10*np.log10(ps[(f>=c/2**(1/12))&(f<c*2**(1/12))].sum()*2/pp[(f>=c/2**(1/12))&(f<c*2**(1/12))].sum()) for c in 100*2**(np.arange(0,38)/6)])
    print('   mono sum vs sides per 1/6 oct from 100 Hz (0 = coherent, -3 = uncorrelated): min',round(g.min(),1),'max',round(g.max(),1),'mean',round(g.mean(),1),np.round(g,0).astype(int).tolist())
print('I&W clean: dry arrival. envelope xcorr of render vs DI')
d,_=sf.read(os.path.expanduser('~/Music/fcb-rig/di-ref.wav'))
def env(x,r=48000,n=240): x=x[:len(x)//n*n].reshape(-1,n); e=np.sqrt((x**2).mean(1)); e=np.log10(e+1e-4); return np.maximum(np.diff(e),0)
def lag(x,d):
    a,b=env(x),env(d); m=min(len(a),len(b)); a,b=a[:m]-a[:m].mean(),b[:m]-b[:m].mean(); c=np.array([ (a[k:]*b[:m-k]).sum() for k in range(0,160)])/np.sqrt((a*a).sum()*(b*b).sum()); q=np.argsort(c)[::-1]; return [(int(i)*5,round(float(c[i]),2)) for i in q[:4]]
for n in ('33-ref-git','33-ref-owner','35-ref-git','35-ref-owner'): x,r=L(n); print(n,lag(x[:,0],d))
x,_=sf.read(O+'../di/uni1.wav')
def fine(a,b,r=48000):  # latency via envelope at 1 ms
    n=48; f=lambda y:(lambda e:np.maximum(np.diff(np.log10(e+1e-3)),0))(np.convolve(np.sqrt((y[:len(y)//n*n].reshape(-1,n)**2).mean(1)),np.ones(4)/4,'same'))
    u,v=f(a),f(b); m=min(len(u),len(v)); u,v=u[:m]-u[:m].mean(),v[:m]-v[:m].mean(); c=[(u[k:]*v[:m-k]).sum() for k in range(0,80)]; return int(np.argmax(c))
for n in ('36-uni1-p0-m0','36-uni1-p-4-m0','36-uni1-p0-m8.7','36-uni1-p-4-m8.7'): y,_=L(n); print(n,'latency ms L,R',fine(y[:,0],x),fine(y[:,1],x))
