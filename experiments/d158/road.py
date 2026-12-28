import json,os,math
def beats(x):
    if isinstance(x,list):
        for y in x: yield from beats(y)
    elif isinstance(x,dict): yield x
for song in ("as-i-am","in-the-name-of-god"):
    v=json.load(open(os.path.expanduser(f"~/Projects/shorts/records/stems/{song}/tab.json")))
    tempo=v["tempo"]; t=0; ev=[]
    for bar in v["bars"]:
        for y in beats(bar["beats"]):
            tempo=y.get("tempo") or tempo
            ev+=[(t,n["s"],n["f"]) for n in y.get("notes") or [] if not n["tie"]]; t+=y["dur"]*60/tempo
    for h,scale in ((1296,1.44),(1049,1.049/.9)):
        px=min(40,1.3*round(28.5*scale)); road=2376-203-40; R=lambda n:(n*.62*px+6)/.94; calm=2*4*60/v["tempo"]; last={}; out=[]
        for i,(a,s,f) in enumerate(ev):
            nx=next((e[0]-a for e in ev[i+1:i+80] if e[1]==s),9); g=min(nx,9 if s not in last else a-last[s]); last[s]=a
            if g<.004: continue
            n=2 if f>9 else 1; near=R(n)/(g*road); a1=calm if near<=.124 else 1/(near-.124); far=g*road/R(n)
            out.append(min(a1,(math.sqrt(1+.496*far)-1)/.248))
        out.sort(); s=max(1.4,min(calm,out[len(out)//100])); print(song,h,"calm",round(calm,2),"steady",round(s,2),"speed vs calm",round(calm/s,2),"old fastest vs calm",round(calm/1.4,2))
