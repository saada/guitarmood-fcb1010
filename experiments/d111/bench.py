"""D111: the mini-games' detection and cost. Run from guitarmood/ (it needs PySide6):

  cd guitarmood && chrt -i 0 nice -n 19 uv run python ../experiments/d111/bench.py [OUT_DIR] [ROUND_S]

1. accuracy.csv: each labelled note set through the games' detection, offline but causal (live_judge's Detector block
   by block, as its worker runs, then the bridge's second look for a note YIN left unread):
   - di: the owner's JP70 DI, 101 notes labelled where coach's CQT and a settled YIN agree (labels.py, di-labels.csv)
   - synth: 91 SIMULATED plucks (Karplus-Strong), every string of B standard, frets 0-12, 1 s apart, -24..-6 dBFS
   - synth-fast: the same notes 0.25 s apart
   Per set: a note's verdict is the first onset within -30..+80 ms of it whose pitch reads: right / wrong class /
   no reading; the same with the first read only (no second look); onset found within 20 / 60 ms; |onset error|.
2. negatives.csv: silence, the noise floor (hum + hiss), a hot hiss, string scrapes, muted pick taps (all SIMULATED):
   onsets a minute, and the ones whose pitch reads (each would be a NOTE HUNT / SHAPE SHIFTER verdict).
3. shapes.csv: every SHAPE SHIFTER chord (33) played as an arpeggio (SIMULATED plucks, 0.4 s apart) into a Shapes
   round: completed, and wrong verdicts. pocket.csv: a POCKET round's beats played SIMULATED with N(0, 20 ms)
   timing: the verdict against the truth (tight / ok / off by the planted offset).
4. realtime.csv: each game played for ROUND_S by a robot (SIMULATED plucks streamed at real time, 512-sample chunks)
   through the real Games bridge, its Ear and live_judge's worker process: pluck -> verdict (ms), the
   bridge's CPU and the worker's per second; then 10 s idle after the round: the CPU, threads and worker left.
Nothing touches the rig, the FCB, ~/.config or ~/Music/fcb-rig (read only: the DI WAVs)."""
import csv
import json
import os
import random
import resource
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "guitarmood/src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import live_judge as lj  # noqa: E402
from guitarmood import minigames as mg  # noqa: E402
from guitarmood import minigames_bridge as mb  # noqa: E402

SR = lj.SR
B7 = (35, 40, 45, 50, 55, 59, 64)  # low B .. high E
GAMES_RT = ("hunt", "shapes", "pocket")
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]


# ---------------------------------------------------------------- SIMULATED plucks
def pluck(midi, dur=0.9, amp=0.3, rng=None, bright=0.5):
    """A plucked string (Karplus-Strong), the excitation's brightness set by where it's picked."""
    rng = rng or np.random.default_rng(0)
    f = 440.0 * 2 ** ((midi - 69) / 12)
    period = max(2, int(round(SR / f)))
    buf = rng.uniform(-1, 1, period)
    k = max(1, int(period * (1 - bright) * 0.3))
    buf = np.convolve(buf, np.ones(k) / k, mode="same")  # a softer pick: a duller start
    n = int(dur * SR)
    y = np.empty(n)
    decay = 0.996 if midi < 50 else 0.994
    for i in range(0, n, period):
        y[i:i + period] = buf[: min(period, n - i)]
        buf = decay * 0.5 * (buf + np.roll(buf, -1))
    y *= np.linspace(1, 0, n) ** 0.4
    return (y / (np.abs(y).max() or 1) * amp).astype(np.float32)


def render(notes, total, noise_db=-70.0, seed=1):
    """notes: [(t, midi, amp)] -> float32 signal with a noise floor."""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 10 ** (noise_db / 20), int(total * SR)).astype(np.float32)
    for t, m, a in notes:
        y = pluck(m, amp=a, rng=rng, bright=rng.uniform(0.3, 0.9))
        k = int(t * SR)
        x[k:k + len(y)] += y[: max(0, len(x) - k)]
    return x


def synth_set(spacing, seed=3):
    rng = random.Random(seed)
    notes, t = [], 0.5
    for s in B7:
        for fret in range(13):
            notes.append((t, s + fret, 10 ** (rng.uniform(-24, -6) / 20)))
            t += spacing
    return notes, t + 1.0


# ---------------------------------------------------------------- detection, offline (causal) as the games run it
def detect(x, new=True, ring=False):
    """[{"i", "t", "first", "late", "midi", "decided"}]: the worker's onsets, then the bridge's second look."""
    ons, when = lj.onsets(x)
    out, loud = [], None
    for k, (o, w) in enumerate(zip(ons, when)):
        nxt = ons[k + 1]["i"] if k + 1 < len(ons) else None
        loud = max(loud if loud is not None else -200.0, o["db"])
        late = how = second = None
        if o["midi"] is None:
            late, how = mb.read_pitch(lambda a, b: x[max(0, a):max(0, b)], o["i"], nxt, o["db"], loud, new=new)
            second = mb.second_look(lambda a, b: x[max(0, a):max(0, b)], o["i"], nxt)
        out.append({"i": o["i"], "t": o["i"] / SR, "first": o["midi"], "late": late, "how": how, "second": second, "db": o["db"], "env": o["env"],
                    "midi": o["midi"] if o["midi"] is not None else late, "decided": w})
    if not ring:
        return out
    kept, prev = [], None  # the Ear's ring rule (pitched games): an onset of the note still ringing, no louder, is dropped
    for d in out:
        if not mb.ringing(prev, d):
            kept.append(d)
        prev = d
    return kept


def judge_notes(name, labels, det, writer):
    """labels: [(t, pc)] -> one accuracy row."""
    right = wrong = none = r1 = w1 = n1 = r2 = w2 = n2 = f20 = f60 = 0
    errs = []
    for t, pc in labels:
        cand = [d for d in det if t - 0.03 <= d["t"] <= t + 0.08]
        near = min((abs(d["t"] - t) for d in det), default=9)
        f20 += near <= 0.020
        f60 += near <= 0.060
        if near <= 0.060:
            errs.append(near)
        got = next((d for d in cand if d["midi"] is not None), None)
        if got is None:
            none += 1
        elif int(round(got["midi"])) % 12 == pc:
            right += 1
        else:
            wrong += 1
        got2 = next((d for d in cand if (d["first"] if d["first"] is not None else d["second"]) is not None), None)
        if got2 is None:
            n2 += 1
        elif int(round(got2["first"] if got2["first"] is not None else got2["second"])) % 12 == pc:
            r2 += 1
        else:
            w2 += 1
        got1 = next((d for d in cand if d["first"] is not None), None)
        if got1 is None:
            n1 += 1
        elif int(round(got1["first"])) % 12 == pc:
            r1 += 1
        else:
            w1 += 1
    n = len(labels)
    row = {"set": name, "notes": n, "right": right, "wrong": wrong, "unread": none,
           "right_pct": round(100 * right / n, 1), "wrong_pct": round(100 * wrong / n, 1),
           "right_of_read_pct": round(100 * right / max(1, right + wrong), 1),
           "yin_only_right_pct": round(100 * r2 / n, 1), "yin_only_wrong_pct": round(100 * w2 / n, 1),
           "first_read_only_right_pct": round(100 * r1 / n, 1), "first_read_only_wrong_pct": round(100 * w1 / n, 1),
           "onset_within_20ms_pct": round(100 * f20 / n, 1), "onset_within_60ms_pct": round(100 * f60 / n, 1),
           "onset_err_median_ms": round(1000 * float(np.median(errs)), 1) if errs else None,
           "onset_err_p90_ms": round(1000 * float(np.percentile(errs, 90)), 1) if errs else None}
    writer.writerow(row)
    print(row, flush=True)
    return row


def accuracy(out):
    rows = []
    with open(out / "accuracy.csv", "w", newline="") as f:
        w = None
        lab = list(csv.DictReader(open(HERE / "di-labels.csv")))
        sets = []
        for p in DIS:
            if p.is_file():
                ll = [(float(r["t"]), int(r["pc"])) for r in lab if r["file"] == p.name and r["kept"] == "1"]
                sets.append((f"di:{p.stem}", lj.read_wav(p), ll))
        for name, spacing in (("synth", 1.0), ("synth-fast", 0.25)):
            notes, total = synth_set(spacing)
            sets.append((name, render(notes, total), [(t, m % 12) for t, m, _ in notes]))
        notes, t = [], 0.5  # every SHAPE SHIFTER chord as an arpeggio, the notes ringing on (0.4 s apart)
        for names in mg.SHAPE_LEVELS:
            for nm in names:
                for m in voicing(mg.chord(nm)):
                    notes.append((t, m, 0.2))
                    t += 0.4
                t += 0.6
        sets.append(("arpeggios", render(notes, t + 1.0), [(tt, m % 12) for tt, m, _ in notes]))
        for name, x, ll in sets:
            det = detect(x)  # SHAPE SHIFTER's read (YIN, then the new partials); the yin_only columns are NOTE HUNT's
            if w is None:
                w = csv.DictWriter(f, fieldnames=["set", "notes", "right", "wrong", "unread", "right_pct", "wrong_pct",
                                                  "right_of_read_pct", "yin_only_right_pct", "yin_only_wrong_pct", "first_read_only_right_pct", "first_read_only_wrong_pct",
                                                  "onset_within_20ms_pct", "onset_within_60ms_pct", "onset_err_median_ms",
                                                  "onset_err_p90_ms"])
                w.writeheader()
            rows.append(judge_notes(name, ll, det, w))
    return rows


def negatives(out):
    rng = np.random.default_rng(11)
    T = 30.0
    n = int(T * SR)
    t = np.arange(n) / SR
    sets = {"silence": np.zeros(n, np.float32),
            "noise-floor": (rng.normal(0, 10 ** (-66 / 20), n) + 10 ** (-60 / 20) * np.sin(2 * np.pi * 50 * t)
                            + 0.5 * 10 ** (-60 / 20) * np.sin(2 * np.pi * 100 * t)).astype(np.float32),
            "hot-hiss": rng.normal(0, 10 ** (-48 / 20), n).astype(np.float32)}
    scrape = np.zeros(n, np.float32)
    for k in range(int(T / 1.5)):  # a pick slid down a wound string: a noise band falling 2.5 kHz -> 400 Hz in 300 ms
        m = int(0.3 * SR)
        noise = rng.normal(0, 1, m)
        fc = np.geomspace(2500, 400, m)
        ph = np.cumsum(2 * np.pi * fc / SR)
        y = noise * (0.6 + 0.4 * np.sin(ph)) * np.hanning(m)
        y = np.convolve(y, np.ones(6) / 6, mode="same")
        y = y / np.abs(y).max() * 10 ** (-20 / 20)
        a = int((0.5 + 1.5 * k) * SR)
        scrape[a:a + m] += y[: n - a].astype(np.float32)
    sets["string-scrape"] = scrape + sets["noise-floor"]
    taps = np.zeros(n, np.float32)
    for k in range(int(T / 1.5)):  # a muted pick tap: a click and a damped thump, no pitch to speak of
        m = int(0.04 * SR)
        tt = np.arange(m) / SR
        y = rng.normal(0, 1, m) * np.exp(-tt / 0.002) + 0.6 * np.sin(2 * np.pi * rng.uniform(70, 140) * tt) * np.exp(-tt / 0.008)
        y = y / np.abs(y).max() * 10 ** (-18 / 20)
        a = int((0.5 + 1.5 * k) * SR)
        taps[a:a + m] += y[: n - a].astype(np.float32)
    sets["muted-taps"] = taps + sets["noise-floor"]
    rows = []
    with open(out / "negatives.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["set", "seconds", "events", "onsets", "onsets_per_min", "hunt_pitched_per_min",
                                          "shapes_pitched_per_min", "shapes_guesses_per_min", "pocket_off_per_min", "pocket_false_beats_per_min", "hunt_verdicts_per_event",
                                          "shapes_verdicts_per_event"])
        w.writeheader()
        for name, x in sets.items():
            det_new, det_yin = detect(x, new=True, ring=True), detect(x, new=False, ring=True)
            ev = 0 if name in ("silence", "noise-floor", "hot-hiss") else int(T / 1.5)
            ph = sum(1 for d in det_yin if d["midi"] is not None)   # NOTE HUNT reads YIN only
            ps = sum(1 for d in det_new if d["midi"] is not None and d["how"] != "new")  # SHAPE SHIFTER's WRONG: YIN reads only
            pn = sum(1 for d in det_new if d["how"] == "new")  # its third-look guesses: they can only take a chord on (1 in 12)
            pr = mg.Pocket(seconds=T, rng=random.Random(1))  # a real POCKET round over the same audio (its rules)
            pr.begin(0.0)
            for d in detect(x, new=False):
                pr.onset({"t": d["t"] - mb.live_bridge.ONSET_BIAS, "db": d["db"], "env": d["env"]}, d["decided"] / SR)
            po = sum(1 for e in pr.events if e["kind"] == "off")
            ph_hits = sum(1 for e in pr.events if e["kind"] in ("tight", "ok"))
            row = {"set": name, "seconds": T, "events": ev, "onsets": len(det_new),
                   "onsets_per_min": round(60 * len(det_new) / T, 1), "hunt_pitched_per_min": round(60 * ph / T, 1),
                   "shapes_pitched_per_min": round(60 * ps / T, 1), "shapes_guesses_per_min": round(60 * pn / T, 1),
                   "pocket_off_per_min": round(60 * po / T, 1), "pocket_false_beats_per_min": round(60 * ph_hits / T, 1),
                   "hunt_verdicts_per_event": round(ph / ev, 2) if ev else None,
                   "shapes_verdicts_per_event": round(ps / ev, 2) if ev else None}
            w.writerow(row)
            rows.append(row)
            print(row, flush=True)
    return rows


def voicing(ch):
    """A chord's tones low to high from the low E string up (B standard), each the first above the last."""
    out, prev = [], 39
    for pc in ch["classes"]:
        m = prev + 1 + ((pc - (prev + 1)) % 12)
        out.append(m)
        prev = m
    return out


def shapes(out):
    rows = []
    for lv, names in enumerate(mg.SHAPE_LEVELS, 1):
        for name in names:
            ch = mg.chord(name)
            ms = voicing(ch)
            notes = [(0.5 + 0.4 * k, m, 0.2) for k, m in enumerate(ms)]
            x = render(notes, 0.5 + 0.4 * len(ms) + 1.0, seed=len(rows) + 5)
            det = detect(x, ring=True)  # the round sees what the Ear sends
            r = mg.Shapes(seconds=60, rng=random.Random(1))
            r.begin(0.0)
            r.shape, r.got, r.since, r.last_pc = ch, 0, -1.0, None
            kinds = []
            for d in det:
                kinds += [e["kind"] for e in r.onset({"midi": d["midi"], "pluck_at": d["t"], "read": d["how"] or "onset"}, d["decided"] / SR)]
            rows.append({"level": lv, "chord": name, "tones": len(ms), "onsets": len(det), "completed": int("shape" in kinds),
                         "wrong": kinds.count("wrong"), "notes_lit": kinds.count("note") + 2 * kinds.count("shape") // 2})
    with open(out / "shapes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    done = sum(r["completed"] for r in rows)
    print(f"shapes: {done}/{len(rows)} completed, wrong verdicts {sum(r['wrong'] for r in rows)}", flush=True)
    return rows


def pocket(out, seed=5):
    rng = np.random.default_rng(seed)
    r = mg.Pocket(seconds=60, rng=random.Random(1))
    plan, played = [], []
    for b in r.beats:
        if b["count"]:
            continue
        if rng.random() < 0.05:
            played.append((b, None))
            continue
        off = float(rng.normal(0, 0.020))
        played.append((b, off))
        plan.append((b["t"] + off, 40 + int(rng.integers(0, 15)), 0.25))
    x = render(plan, r.beats[-1]["t"] + 1.5, seed=seed)
    det = detect(x)
    r.begin(0.0)
    verdicts = {}
    for d in det:  # coach's onset sits ONSET_BIAS after the attack (D65): the bridge takes it off the same way
        t = d["t"] - mb.live_bridge.ONSET_BIAS
        for e in r.onset({"t": t, "pluck_at": t, "midi": None, "db": d["db"], "env": d["env"]}, d["decided"] / SR):
            if e.get("beat"):
                verdicts[e["beat"]] = e["kind"]
    r.advance(1e9, 1e9)
    for k, b in enumerate(r.beats):
        if r.done[k] == "miss":
            verdicts.setdefault(b["n"], "miss")
    rows = []
    for b, off in played:
        truth = "miss" if off is None else "tight" if abs(off) <= mg.POCKET_TIGHT else "ok" if abs(off) <= mg.POCKET_OK else "off"
        got = verdicts.get(b["n"], "miss")
        rows.append({"beat": b["n"], "bpm": b["bpm"], "offset_ms": None if off is None else round(1000 * off, 1),
                     "truth": truth, "verdict": got})
    with open(out / "pocket.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    agree = sum(1 for x in rows if x["truth"] == x["verdict"] or (x["truth"] == "off" and x["verdict"] == "miss"))
    conf = {}
    for x in rows:
        conf[(x["truth"], x["verdict"])] = conf.get((x["truth"], x["verdict"]), 0) + 1
    print(f"pocket: {agree}/{len(rows)} verdicts agree with the planted timing; extras {r.extra}; {sorted(conf.items())}", flush=True)
    errs = [d["t"] - mb.live_bridge.ONSET_BIAS - (b["t"] + off) for b, off in played if off is not None
            for d in det if abs(d["t"] - (b["t"] + off)) < 0.05]
    print("pocket onset error median/p90 ms", round(1000 * float(np.median(errs)), 1), round(1000 * float(np.percentile(np.abs(errs), 90)), 1))
    return rows, agree, r


# ---------------------------------------------------------------- real time: the bridge, its Ear, the worker, a robot
class StreamCapture:
    """practice_coach.Capture's contract (listen, unlisten, alive, close, samples) fed by a synthesiser at real time
    in 512-sample chunks; pluck(midi) starts a note in the next chunk and returns its true monotonic time."""

    def __init__(self, seed=9):
        self._listeners = []
        self.samples = 0
        self._notes = []  # (start index, samples)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._rng = np.random.default_rng(seed)
        self._t0 = None
        self.plucks = []
        self.cpu = self.synth_cpu = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True, name="bench-capture")
        self._thread.start()

    def _run(self):
        self._t0 = time.monotonic()
        k = 0
        c0 = time.thread_time()
        while not self._stop.is_set():
            self.cpu = time.thread_time() - c0  # the stand-in guitar's own CPU (not GuitarMood's): taken off the bridge's
            k += 1
            due = self._t0 + k * lj.BLOCK / SR
            d = due - time.monotonic()
            if d > 0:
                time.sleep(d)
            x = self._rng.normal(0, 10 ** (-70 / 20), lj.BLOCK).astype(np.float32)
            a = self.samples
            with self._lock:
                keep = []
                for s, y in self._notes:
                    o = a - s
                    if o < len(y):
                        lo = max(0, -o)
                        seg = y[max(0, o): max(0, o) + lj.BLOCK - lo]
                        x[lo:lo + len(seg)] += seg
                        keep.append((s, y))
                self._notes = keep
            self.samples += lj.BLOCK
            now = time.monotonic()
            for fn in list(self._listeners):
                fn(now, x, self.samples)

    def pluck(self, midi, amp=0.25):
        c0 = time.thread_time()
        y = pluck(midi, amp=amp, rng=self._rng, bright=float(self._rng.uniform(0.3, 0.9)))
        self.synth_cpu += time.thread_time() - c0
        with self._lock:
            s = self.samples + lj.BLOCK  # starts at the next chunk's first sample
            self._notes.append((s, y))
        t = self._t0 + s / SR  # that sample's time on the stream's own clock
        self.plucks.append((t, midi))
        return t

    def listen(self, fn):
        self._listeners.append(fn)

    def unlisten(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def alive(self):
        return not self._stop.is_set()

    def close(self):
        self._stop.set()
        self._thread.join(2)


def proc_cpu(pid):
    try:
        f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError):
        return None


def realtime(out, seconds):
    from PySide6.QtCore import QCoreApplication, QTimer
    app = QCoreApplication.instance() or QCoreApplication([])
    for g in mg.GAMES:
        g["seconds"] = seconds
    rows, idle = [], []
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="d111-"))
    for game in GAMES_RT:
        cap_box, worker_box = {}, {}
        rng = random.Random(21)

        def make_capture():
            cap_box["c"] = StreamCapture()
            return cap_box["c"]

        def make_ear(on_note, pitch):
            e = mb.Ear(on_note, pitch=pitch, capture=make_capture, spawn=lambda: worker_box.setdefault("w", mb.live_bridge.spawn_worker()))
            return e

        class FakeMet:  # the click's clock: position = now - start (D109 measured mpv's own; none plays here)
            def __init__(self, wav, secs):
                self.t0 = None

            def start(self):
                self.t0 = time.monotonic()

            def position(self, at=None):
                at = time.monotonic() if at is None else at
                return None if self.t0 is None else at - self.t0

            def stop(self):
                pass

        met_box = {}

        def make_met(wav, secs):
            met_box["m"] = FakeMet(wav, secs)
            return met_box["m"]

        # round trip = the modelled out + capture delays, so the click's clock and the stream's agree (no PipeWire here)
        rt = 1000 * (1.5 * 512 / SR + mb.live_bridge.capture_s())
        g = mb.Games(store=mg.Store(tmp / f"{game}.json"), ear=make_ear, metronome=make_met, round_trip=lambda: rt,
                     rng=random.Random(4))
        verdicts = []
        g.verdict.connect(lambda e: verdicts.append(dict(e)))
        plucked = {}  # true pluck monotonic -> what
        state = {"target": None, "got": -1}

        def robot():
            s = g.state
            if s.get("phase") != "round" or "c" not in cap_box:
                return
            rd = s.get("round") or {}
            t = rd.get("target")
            if game == "hunt" and t and (t["text"], s["stamp"]) != state["target"] and t["text"] != state.get("last_text"):
                state["target"] = (t["text"], s["stamp"])
                state["last_text"] = t["text"]
                pc = mg.pc_of(t["text"])
                wrong = rng.random() < 0.1
                m = rng.choice(B7)
                midi = m + ((pc + (2 if wrong else 0) - m) % 12)

                def go(midi=midi):
                    if g.state.get("phase") == "round":
                        plucked[cap_box["c"].pluck(midi)] = midi
                        if midi % 12 != pc:  # then the right one
                            QTimer.singleShot(700, lambda: plucked.__setitem__(cap_box["c"].pluck(midi + 10), midi + 10) if g.state.get("phase") == "round" else None)
                QTimer.singleShot(int(rng.uniform(500, 1100)), go)
            if game == "shapes" and t:
                key = (t["text"], sum(1 for n in t["notes"] if n["done"]), rd.get("wrong"))  # a WRONG: try again
                if key != state["target"]:
                    state["target"] = key
                    nxt = next((n for n in t["notes"] if n["next"]), None)
                    if nxt:
                        pc = mg.pc_of(nxt["n"])
                        midi = 45 + ((pc - 45) % 12) + 12 * (key[1] >= 2)
                        QTimer.singleShot(int(rng.uniform(350, 600)),
                                          lambda midi=midi: plucked.__setitem__(cap_box["c"].pluck(midi), midi)
                                          if g.state.get("phase") == "round" else None)

                        def retry(key=key):  # no verdict (unread, or read as the note before): pick it again
                            if state["target"] == key and g.state.get("phase") == "round":
                                state["target"] = None
                                robot()
                        QTimer.singleShot(1500, retry)

        g.stateChanged.connect(robot)

        def pocket_plan():  # pluck on every beat, N(0, 15 ms), from the click's clock, on a thread (timers drift)
            r = g._round
            m = met_box["m"]
            jit = np.random.default_rng(31)

            def run():
                for b in r.beats:
                    due = m.t0 + b["t"] + float(jit.normal(0, 0.015)) - lj.BLOCK / SR  # the next chunk starts it
                    while time.monotonic() < due:
                        time.sleep(min(0.002, max(0.0, due - time.monotonic())))
                    if g.state.get("phase") != "round" or "c" not in cap_box:
                        return
                    plucked[cap_box["c"].pluck(45 + int(jit.integers(0, 12)))] = 45
            threading.Thread(target=run, daemon=True, name="bench-robot").start()

        g.setShown(True)
        g.pick(game)
        ru0 = resource.getrusage(resource.RUSAGE_SELF)
        t0 = time.monotonic()
        g.go()
        if game == "pocket":
            QTimer.singleShot(0, pocket_plan)
        done = {"end": None}

        def watch():
            if g.state.get("phase") == "end" and done["end"] is None:
                done["end"] = time.monotonic()
                done["ru"] = resource.getrusage(resource.RUSAGE_SELF)
                done["wcpu"] = worker_box["w"] and proc_cpu(worker_box["w"].pid)
        g.stateChanged.connect(watch)
        wpid = None
        wcpu_at = []
        deadline = time.monotonic() + seconds + 40
        while done["end"] is None and time.monotonic() < deadline:
            app.processEvents()
            if wpid is None and "w" in worker_box:
                wpid = worker_box["w"].pid
            if wpid is not None:
                c = proc_cpu(wpid)
                if c is not None:
                    wcpu_at.append((time.monotonic(), c))
            time.sleep(0.005)
        ru1 = done.get("ru") or resource.getrusage(resource.RUSAGE_SELF)
        dur = (done["end"] or time.monotonic()) - t0
        own_cpu = (ru1.ru_utime + ru1.ru_stime) - (ru0.ru_utime + ru0.ru_stime)
        if "c" in cap_box:  # the stand-in guitar runs in this process: its synthesis isn't GuitarMood's
            own_cpu -= cap_box["c"].cpu + cap_box["c"].synth_cpu
        worker_cpu = (wcpu_at[-1][1] - wcpu_at[0][1]) if len(wcpu_at) > 1 else None
        worker_span = (wcpu_at[-1][0] - wcpu_at[0][0]) if len(wcpu_at) > 1 else None
        # pluck -> verdict: each verdict's pluck_at is the bridge's estimate; the truth is the stream's own pluck time
        lat = []
        truths = sorted(plucked)
        for e in verdicts:
            if e.get("kind") in ("miss", "over") or e.get("latency_ms") is None:
                continue
            est = e["at"] - e["latency_ms"] / 1000
            near = min(truths, key=lambda t: abs(t - est), default=None)
            if near is not None and abs(near - est) < 0.15:
                lat.append(1000 * (e["at"] - near))
        res = g.state.get("end") or {}
        kinds = [e.get("kind") for e in verdicts]
        row = {"game": game, "round_s": round(dur, 1), "plucks": len(plucked), "verdicts": len(verdicts),
               "kinds": json.dumps({k: kinds.count(k) for k in sorted(set(kinds))}), "score": res.get("score"),
               "pluck_to_verdict_median_ms": round(float(np.median(lat)), 1) if lat else None,
               "pluck_to_verdict_p90_ms": round(float(np.percentile(lat, 90)), 1) if lat else None,
               "pluck_to_verdict_max_ms": round(float(np.max(lat)), 1) if lat else None,
               "with_capture_model_median_ms": round(float(np.median(lat)) + 1000 * mb.live_bridge.capture_s(), 1) if lat else None,
               "bridge_cpu_pct": round(100 * own_cpu / dur, 2),
               "worker_cpu_pct": round(100 * worker_cpu / worker_span, 2) if worker_cpu is not None and worker_span else None,
               "dropped": 0}
        rows.append(row)
        print(row, flush=True)
        # idle after the round: nothing of the round may be left running
        ru_a, ta = resource.getrusage(resource.RUSAGE_SELF), time.monotonic()
        while time.monotonic() - ta < 10:
            app.processEvents()
            time.sleep(0.05)
        ru_b = resource.getrusage(resource.RUSAGE_SELF)
        alive = [t.name for t in threading.enumerate() if t.name.startswith(("games-", "bench-capture"))]
        w = worker_box.get("w")
        idle.append({"after": game, "seconds": 10, "cpu_pct": round(100 * ((ru_b.ru_utime + ru_b.ru_stime) - (ru_a.ru_utime + ru_a.ru_stime)) / 10, 3),
                     "threads_left": ";".join(alive), "worker_exit": None if w is None else w.poll(),
                     "capture_closed": int(not cap_box["c"].alive()) if "c" in cap_box else None})
        print(idle[-1], flush=True)
        g.setShown(False)
        g.shutdown()
    with open(out / "realtime.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(out / "idle.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(idle[0]))
        w.writeheader()
        w.writerows(idle)
    return rows, idle


def main(argv):
    out = Path(argv[1]) if len(argv) > 1 else HERE
    seconds = float(argv[2]) if len(argv) > 2 else 40.0
    out.mkdir(parents=True, exist_ok=True)
    only = argv[3] if len(argv) > 3 else ""  # "offline" or "realtime": one part, its own meta
    mf = out / "bench-meta.json"
    try:
        meta = json.loads(mf.read_text())
    except (OSError, ValueError):
        meta = {}
    meta["cpus"] = os.cpu_count()
    if only != "realtime":
        meta["offline"] = {"started": time.strftime("%Y-%m-%d %H:%M:%S")}
        accuracy(out)
        negatives(out)
        shapes(out)
        pocket(out)
        meta["offline"]["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if seconds > 0 and only != "offline":
        m = meta["realtime"] = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "round_s": seconds,
                                "load": os.getloadavg()}
        realtime(out, seconds)
        m["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        m["load_end"] = os.getloadavg()
    mf.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main(sys.argv)
