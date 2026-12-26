import sys,os; sys.path.insert(0,'experiments/d117'); sys.path.insert(0,'.')
import csv
exec(open(os.environ['D117']+'/an3.py').read().split("print('ALIGN")[0])
import rigsim
w=csv.writer(open('experiments/d117/pairs.csv','w')); w.writerow('preset variant lufs_l lufs_r right_minus_left_db lag_ms corr mono_dip_db dip_hz mono_315 mono_1k mono_200_500_mean mono_lufs_minus_stereo'.split())
for s in ('34','36','37','33','35'):
    for v in ('now','off50','off50nowob','alignoffX','bal50','bal50alignoff'):
        x,r=L(f'{s}-ref-X{v}'); kw=rigsim.k_weight(x)**2; l,q=rigsim.lufs(kw[:,0]),rigsim.lufs(kw[:,1]); g=fold(x,r); fr=100*2**(np.arange(0,38)/6); mm=x.mean(1)[:,None]; ml=rigsim.lufs(2*(rigsim.k_weight(mm)**2)[:,0])-rigsim.lufs(kw.sum(1))
        near=lambda h:round(float(g[np.argmin(abs(fr-h))]),1)
        row=[s,v,round(l,1),round(q,1),round(q-l,1),*lagc(x,r),round(float(g.min()),1),int(fr[g.argmin()]),near(315),near(1000),round(float(g[6:15].mean()),1),round(ml,1)]; print(*row); w.writerow(row)
