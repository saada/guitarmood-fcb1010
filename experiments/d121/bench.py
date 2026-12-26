"""D121's bench: any preset, as the pedal plays it, through `rigd render` (gate, match, whammy, wah/vibe,
the real TONE3000, tails, chorus, High Cut, limiter), offline, from a config in a scratch folder.

It adds to D117's chain.py: footswitch presses as MIDI (`press=[22]`, through TONE3000's own MIDI map),
each preset's chorus and vibe as they load, and the image numbers of one render.
D117=<scratch dir> PYTHONPATH=. python experiments/d121/<script>. Reads the live files, writes none, and
stops while the owner's rig runs. Never more than 3 at a time."""
import copy, importlib.util, json, os, subprocess, sys, time
from pathlib import Path
import numpy as np, soundfile as sf
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "d117"))
import chain as c  # noqa: E402
from measure import cut, psd, third, err, width, C, BANDS, bands  # noqa: E402,F401
import rigsim, qtractor_rig as qr, tone3000 as t3k  # noqa: E402
S, DI = c.S, c.FM / "di-ref.wav"
STEMS = [f.stem for f in sorted(t3k.RIGS.glob("*.json"))]


_spec = importlib.util.spec_from_file_location("rigd_export", c.REPO / "rig-host/export.py")
EXPORT = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(EXPORT)
LEAD = "BB:6E:7F"  # SW8 since D121: the lead scene, absolute (fx.py)


def bank_ccs(pc):
    """(SW8's CC, SW9's CC) in the bank that plays this preset."""
    import rig
    bank = next(b for b, _, p, _ in rig.SONGS if p == pc)
    t = {sw: cc for sw, cc, _ in rig.toggles(bank)}
    return t[8], t[9]


def plug(inst, label, on, ports):
    for p in inst["pre"] + inst["post"]:
        if p["label"] == label:
            p["activated"] = bool(on)
            p["params"].update({str(k): float(v) for k, v in ports.items()})


def render(stem, tag, di=DI, cells=None, params=None, edit=None, press=(), at=None, fx=True, keep=True, sheet="git", match=0.0, tail=0.0):
    """press: footswitch CCs, before the DI, or `at` seconds into it (a rigd with D120's timed MIDI: RIGD=path)."""
    out = S / "out" / f"{tag}.wav"
    if keep and out.exists():
        return sf.read(out)[0][36000:]
    r = c.rig_of(stem, sheet, cells, edit)
    if params:
        r["params"] = r.get("params", {}) | params
    stages = []
    state = t3k.load_t3kb(rigsim.state_for(r, rigsim.base_state(), stages))
    m = state.child("MidiMappings"); m.set("channel", 0)
    clean = r.get("instance") == "clean" or r.get("scene") in ("clean", "acoustic")
    m.children = [t3k.Node("Mapping").set("targetId", t).set("source", "cc").set("number", cc)
                  for t, cc in (qr.TONE3000_MIDI_MAP if clean else qr.HEAVY_MIDI_MAP)]
    w = S / "cfg" / tag; w.mkdir(parents=True, exist_ok=True)
    (w / "s.t3kb").write_bytes(t3k.dump_t3kb(state))
    cfg, name = copy.deepcopy(c.LIVE), "clean" if clean else "heavy"
    inst = next(i for i in cfg["instances"] if i["name"] == name)
    inst["state"], inst["tails"] = str(w / "s.t3kb"), []
    for i, st in enumerate(stages):
        f = w / f"tail{i}.wav"; f.write_bytes(qr.tail_wav(st))
        inst["tails"].append({"file": str(f), "mix": st["mix"], "enabled": True})
    if "fx" in r and fx:
        cfg["fx"] = EXPORT.fx_section([r]) | {"start": r["pc"]}
    hz = qr.hicut_hz(qr.hicut_cc(r["daw"]["hicut_hz"]))
    plug(inst, "Clean High Cut" if clean else "High Cut", True, {23: hz})
    ch = qr.CHORUS_DEFAULT | {k: v for k, v in r.get("chorus", {}).items() if k in qr.CHORUS_DEFAULT}
    on = fx and ("chorus" in r if clean else bool(r.get("chorus", {}).get("on")))
    plug(inst, "Clean Chorus" if clean else "Chorus", on, {13: ch["rate_hz"], 21: ch["depth_ms"], 47: 100 * ch["mix"]})
    for p in cfg["front"]:
        if p["label"] == "Guitar Match":
            p["params"]["3"] = float(match)
            for port in ("15", "19", "23", "27", "31", "35"): p["params"][port] = 0.0
    (w / "config.json").write_text(json.dumps(cfg))
    if tail:  # silence after the DI, for a delay's repeats
        x, sr = sf.read(di); x = x if x.ndim == 1 else x[:, 0]
        di = w / "di.wav"; sf.write(di, np.r_[x, np.zeros(int(tail * sr))].astype("float32"), sr, subtype="FLOAT")
    env = os.environ | {"HOME": str(S / "home"), "XDG_CONFIG_HOME": str(S / "home/.config"),
                        "LV2_PATH": f"{Path.home()}/.lv2:/usr/lib/lv2:/usr/local/lib/lv2"}
    if c.live(): raise SystemExit("LIVE: stopped")
    p = subprocess.Popen(["nice", "-n", "19", os.environ.get("RIGD", str(c.RIGD)), "render", str(w / "config.json"), name, str(di), str(out),
                          *((f"{at:g}@" if at else "") + (cc if isinstance(cc, str) else f"B0:{cc:02X}:7F") for cc in press)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    while p.poll() is None:
        time.sleep(0.3)
        if c.live(): p.kill(); p.wait(); out.unlink(missing_ok=True); raise SystemExit("LIVE: render stopped")
    text = p.stdout.read().decode(errors="replace")
    if p.returncode or not out.exists(): raise RuntimeError(text[-1200:])
    for f in w.iterdir(): f.unlink()  # a state is megabytes
    w.rmdir()
    return sf.read(out)[0][36000:]


FR = 100 * 2 ** (np.arange(0, 35) / 6)  # 1/6-octave bands, 100 Hz to 5 kHz


def fold(x, r=48000):
    """The mono sum against the two sides, dB per 1/6 octave: 0 = the sides add up, -3 = unrelated, lower = a hole."""
    f, ps = psd(x.mean(1), r); _, pp = psd(x, r)
    sel = [(f >= q / 2 ** (1 / 12)) & (f < q * 2 ** (1 / 12)) for q in FR]
    return np.array([10 * np.log10(ps[s].sum() * 2 / pp[s].sum()) for s in sel])


def lag(x, r=48000):
    a = x[r:9 * r]; n = 1 << 20
    q = np.fft.irfft(np.fft.rfft(a[:, 1], n) * np.conj(np.fft.rfft(a[:, 0], n))); m = int(.06 * r)
    q = np.r_[q[-m:], q[:m + 1]] / np.sqrt((a[:, 0] ** 2).sum() * (a[:, 1] ** 2).sum()); i = np.argmax(abs(q))
    return (i - m) / r * 1e3, float(q[i]), float(q[m])


def image(x):
    kw = rigsim.k_weight(x) ** 2; l, q, t = rigsim.lufs(kw[:, 0]), rigsim.lufs(kw[:, 1]), rigsim.lufs(kw.sum(1))
    g = fold(x); ms, peak, zero = lag(x); mono = rigsim.lufs(2 * (rigsim.k_weight(x.mean(1)[:, None]) ** 2)[:, 0])
    return dict(lufs=round(t, 2), r_l=round(q - l, 2), lag_ms=round(ms, 2) + 0, corr=round(zero, 2), corr_peak=round(peak, 2),
                dip=round(float(g.min()), 1), dip_hz=int(FR[g.argmin()]), low_mean=round(float(g[6:15].mean()), 1), mono_loss=round(mono - t, 2))
