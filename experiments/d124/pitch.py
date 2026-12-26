import sys,numpy as np,soundfile as sf
x,sr=sf.read(sys.argv[1]);x=x.mean(1)[int(.75*sr):]
out=[]
for s in range(1,23):
    y=x[int((s+.1)*sr):int((s+.45)*sr)]; y=y*np.hanning(len(y)); Y=np.abs(np.fft.rfft(y,1<<18)); f=np.fft.rfftfreq(1<<18,1/sr)
    c=[(sum(np.interp(h*g,f,Y)/h**.5 for h in (1,2)) - .8*np.interp(g/2,f,Y),g) for g in 220*2**(np.arange(-14,3,.1)/12)]
    out.append(round(12*np.log2(max(c)[1]/220),1) if 20*np.log10(np.sqrt((x[int((s+.1)*sr):int((s+.45)*sr)]**2).mean())+1e-9)>-45 else None)
print(sys.argv[1].split('/')[-1],out)
