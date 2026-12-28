import json,socket,subprocess,sys,time,threading,os
import wave,struct
d=os.environ["D"]
def make(p,click):
    if os.path.exists(p): return
    w=wave.open(p,"wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
    b=bytearray(44100*4*60)
    if click:
        for s in range(1,60):
            for i in range(40): struct.pack_into("<hh",b,(44100*s+i)*4,26000,26000)
    w.writeframes(bytes(b)); w.close()
make(d+"/click.wav",1); make(d+"/quiet.wav",0)
MIX="[aid1]aformat=channel_layouts=stereo,pan=4.0|c0=c0|c1=c1[b];[aid2]aformat=channel_layouts=stereo,pan=4.0|c2=c0|c3=c1[g];[b][g]amix=inputs=2:normalize=0[ao]"
def flt(g): return f"@mix:lavfi=[asplit[a][b];[a]pan=stereo|c0=c0|c1=c1[x];[b]pan=stereo|c0=c2|c1=c3,volume@guitar={g:.4f}[y];[x][y]amix=inputs=2:normalize=0,volume@all=1.00000],scaletempo2"
def case(name,under,steps,secs):
    sock=f"{d}/{name}.sock"
    a=["mpv","--no-config","--no-video","--no-terminal","--idle=no",f"--input-ipc-server={sock}","--start=0.0","--end=58.0","--speed=1.0"]
    a+= [f"--af={flt(0.3)}",f"--audio-files-append={d}/quiet.wav",f"--lavfi-complex={MIX}"] if under else ["--af=scaletempo2,lavfi=[volume=0dB]"]
    a+=["--pause","--ao=jack","--jack-name=Practice","--jack-port=ear:in","--jack-autostart=no",f"{d}/click.wav"]
    ear=subprocess.Popen([d+"/ear"],stdout=subprocess.PIPE,text=True); assert ear.stdout.readline().strip()=="ready"
    hits=[]; threading.Thread(target=lambda:[hits.append(float(x)) for x in ear.stdout],daemon=True).start()
    m=subprocess.Popen(a)
    s=socket.socket(socket.AF_UNIX)
    for _ in range(100):
        try: s.connect(sock); break
        except OSError: time.sleep(.05)
    f=s.makefile("rw"); rid=0
    def ask(*c):
        nonlocal rid; rid+=1; t=time.monotonic(); f.write(json.dumps({"command":list(c),"request_id":rid})+"\n"); f.flush()
        while True:
            r=json.loads(f.readline())
            if r.get("request_id")==rid and "error" in r: return t,r
    while ask("get_property","time-pos")[1].get("data") is None: time.sleep(.02)
    time.sleep(1); ask("set_property","pause",False); t0=time.monotonic(); says=[]; speed=1.0; todo=list(steps); marks=[]
    while time.monotonic()-t0<secs:
        if todo and time.monotonic()-t0>todo[0][0]:
            _,what,v=todo.pop(0)
            if what=="seek":
                if under: ask("set_property","af",flt(0.3))
                ask("seek",v,"absolute+exact")
            else: ask("set_property","speed",v); speed=v
            marks.append((time.monotonic(),what,v))
        t,r=ask("get_property","time-pos")
        if r.get("data") is not None: says.append((t,r["data"],speed))
        time.sleep(.025)
    m.terminate(); m.wait(); ear.terminate(); ear.wait()
    out=[]; 
    for h in hits:
        b=[x for x in says if x[0]<=h]
        if not b: continue
        t,p,sp=b[-1]; at=p+(h-t)*sp; out.append((h-t0,at-round(at)))
    seg=[0]+[k-t0 for k,_,_ in marks]+[1e9]; names=["start"]+[f"{w} {v}" for _,w,v in marks]
    for i,nm in enumerate(names):
        e=[x*1000 for h,x in out if seg[i]+.6<h<seg[i+1]]; hh=[h for h,x in out if seg[i]+.6<h<seg[i+1]]
        if e: print(f"{name:10s} after {nm:9s}: shown minus heard, ms: first {e[0]:6.1f} last {e[-1]:6.1f} min {min(e):6.1f} max {max(e):6.1f}; seconds between clicks {(hh[-1]-hh[0])/max(1,len(hh)-1):.4f} ({len(e)} clicks)",flush=True)
S=[(9,"seek",4.0),(15,"speed",0.9),(21,"speed",1.0)]
for n,u in (("before#175",0),("now",1)): case(n,u,S,28)
