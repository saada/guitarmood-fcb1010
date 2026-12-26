import os; exec(open(os.environ['D117']+'/an5.py').read().split("for v in ('Yinv'")[0]); import csv
rf=third(*psd(*cut(R+'stems/as-i-am/guitar.flac',324,360))); rm=third(*psd(cut(R+'stems/as-i-am/guitar.flac',324,360)[0].mean(1),44100))
for n in ('36-solo-lead-p-4-m0','36-solo-Ylead0'):
    x,r=L(n); t=third(*psd(x.mean(1),r)); e,d=err(t,rm); print(n,'mono-sum err vs record mono',round(e,2),np.round(d[7:21],1).tolist(),'sides err',round(err(third(*psd(x,r)),rf)[0],2))
d,_=cut(os.environ['D117']+'/di/plk.wav'); r=48000
on=lambda y,i:(lambda s:(lambda e:int(np.argmax(e>.5*e.max())))(np.convolve(np.abs(np.diff(y[s-240:s+int(.12*r)],prepend=0)),np.ones(48)/48,'same')))(int((.5+i*.35)*r))
x,_=L('36-plk-blank-p-4'); print(sorted(round((on(x[:,0],i)-on(d[:,0],i))/48,1) for i in range(30)))
w=csv.writer(open('experiments/d117/bands.csv','w')); w.writerow(['render','err_vs_record_100_6k3_db','rms_dbfs',*BANDS,'corr','side_mid_db']+[f't{c}' for c in C])
refs={'solo':rf,'soloq':rf,'uni1':third(*psd(*cut(R+'stems/in-the-name-of-god/guitar.flac',470.6,509.8))),'ref':third(*psd(*cut(R+'stems/as-i-am/guitar.flac',40,100)))}
for f in sorted(glob.glob(O+'*.wav')):
    n=os.path.basename(f)[:-4]; k=n.split('-')[1]
    if k not in ('solo','soloq','uni1','ref','boden','palm'): continue
    x,r=L(n); t=third(*psd(x,r)); a=width(x,r)['all']; w.writerow([n,round(err(t,refs[k])[0],2) if k in refs and n[:2]=='36' else '',round(float(20*np.log10(np.sqrt((x**2).mean()))),1),*bands(*psd(x,r)).values(),a[1],float(a[0]),*np.round(t,1).tolist()])
