# /// script
# dependencies=["numpy","alsa-midi"]
# ///
import sys,json
sys.path.insert(0,'.')
import tone3000 as t
seen=set()
for n in (33,34,35,36,37):
    r=[x for x in t.load_rigs() if x['pc']==n][0]
    for side in('left','right'):
        for b in r.get(side,[]):
            if b['type']!='nam': continue
            k=(b['tone_id'],b['model_id'])
            rec=t.tone_record(k[0]); 
            m=t.model_of(*k); 
            raw=t.model_file(m)
            try:
                j=json.loads(raw); md=j.get('metadata') or {}
            except Exception as e: md={'err':str(e)}; j={}
            print(n,side,b['role'],'in_db',b.get('in_db'),'out_db',b.get('out_db'),'eq',b.get('eq'),b.get('eq_pre'),'en',b['enabled'])
            if k in seen: continue
            seen.add(k)
            print('   ',rec.get('title'),'|',rec.get('gear'),'|',m.get('name'),'|',j.get('architecture'),j.get('sample_rate'))
            print('   ',{a:v for a,v in md.items() if a not in('date','training')})
            print('   ',(rec.get('description') or '')[:600].replace('\n',' '))
