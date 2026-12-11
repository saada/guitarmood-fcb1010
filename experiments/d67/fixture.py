"""A made-up Shorts folder for D67: three Sections, a beat grid, twelve scored passes and three
Takes with real WAVs, so the phone remote runs on the files Practice writes without touching the
owner's. Point SHORTS_SECTION at build(dir) before practice.py is imported.

  uv run --project guitarmood python experiments/d67/fixture.py DIR
"""

import hashlib
import json
import sys
import wave
from pathlib import Path

import numpy as np

SR = 48000
GRID_VERSION = 2  # practice_coach.GRID_VERSION


def wav(path, seconds, hz, float32=True, seed=0):
    t = np.arange(int(SR * seconds)) / SR
    rng = np.random.default_rng(seed)
    x = 0.3 * np.sin(2 * np.pi * hz * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * t)) + 0.01 * rng.standard_normal(len(t))
    st = np.stack([x, x], 1)
    if float32:  # Qtractor's WAVs are float (WAVE_FORMAT_IEEE_FLOAT): written by hand, wave can't
        data = st.astype("<f4").tobytes()
        fmt = (3).to_bytes(2, "little") + (2).to_bytes(2, "little") + SR.to_bytes(4, "little") + \
              (SR * 8).to_bytes(4, "little") + (8).to_bytes(2, "little") + (32).to_bytes(2, "little")
        path.write_bytes(b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVE" + b"fmt " + (16).to_bytes(4, "little")
                         + fmt + b"data" + len(data).to_bytes(4, "little") + data)
    else:
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(3)
            w.setframerate(SR)
            pcm = (np.clip(st, -1, 1) * (2 ** 23 - 1)).astype("<i4")
            w.writeframes(pcm.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())


def build(root):
    root = Path(root)
    shorts = root / "shorts"
    (shorts / "sections").mkdir(parents=True, exist_ok=True)
    rec = root / "records"
    rec.mkdir(exist_ok=True)
    songs = [("as-i-am-solo", "As I Am · solo", 312.0, 354.5, True), ("unison", "In the Name of God · unison", 401.0, 419.0, True),
             ("lie-riff", "Lie · main riff", 22.0, 40.0, False)]
    for i, (sid, name, cue, end, backing) in enumerate(songs):
        r = rec / f"{sid}.flac"
        r.write_bytes(b"fLaC")
        s = {"name": name, "record": str(r), "cue": cue, "end": end, "first_note": cue + 4.0, "order": i}
        if backing:
            b = rec / f"{sid}-backing.flac"
            b.write_bytes(b"fLaC")
            s["backing_record"] = str(b)
        (shorts / "sections" / f"{sid}.json").write_text(json.dumps(s, indent=1))
    sid, name, cue, end, _ = songs[0]
    cur = json.loads((shorts / "sections" / f"{sid}.json").read_text())
    (shorts / "section.json").write_text(json.dumps({**cur, "id": sid}, indent=1))
    key = f"{cur['record']}|{cue:.3f}|{end:.3f}"
    (shorts / "practice-state.json").write_text(json.dumps({"hear": "backing", "click": "count-in", "trainer": True,
                                                            "speeds": {key: 0.65}, "loops": {key: [4, 6]}}, indent=1))
    # the beat grid (studio_analysis.py grid), a bar every 2.4 s from the first note
    gkey = hashlib.sha1(f"{cur['record']}|{cue:.3f}|{end:.3f}|{GRID_VERSION}".encode()).hexdigest()[:16]
    (shorts / "grids").mkdir(exist_ok=True)
    downs = [round(cue + 4.0 + 2.4 * i, 3) for i in range(int((end - cue - 4.0) / 2.4) + 1)]
    (shorts / "grids" / f"{gkey}.json").write_text(json.dumps({"downbeats": downs, "beats": [], "steady": True}))
    # twelve passes, getting better, the last two clean
    rng = np.random.default_rng(65)
    lines = []
    for i in range(12):
        speed = 0.55 if i < 5 else 0.6 if i < 9 else 0.65
        expected = 96
        hit = min(expected, int(70 + 2.4 * i + rng.integers(0, 4)))
        within = round(min(0.86, 0.5 + 0.03 * i), 3)
        extra = max(2, 14 - i)
        clean = i >= 10
        if clean:
            hit, within, extra = 92, 0.81, 5
        bars = [{"bar": b, "start": downs[b], "end": downs[b] + 2.4, "hit": round(float(min(1.0, max(0.3, hit / expected + rng.normal(0, 0.12)))), 3),
                 "notes": 6, "hits": 5} for b in range(len(downs) - 1)]
        score = round(100 * (hit / (expected + 0.5 * extra)) * (0.7 + 0.3 * (within + 0.1)), 1)
        lines.append(json.dumps({"t": f"2026-12-10T19:{10 + i:02d}:00", "section": sid, "name": name, "key": key, "speed": speed,
                                 "loop": None, "score": score, "clean": clean, "expected": expected, "hit": hit,
                                 "missed": expected - hit, "extra": extra, "pitch_ok": round(0.9 + 0.005 * i, 3),
                                 "timing": {"within_25ms": within, "mean_ms": 4.0, "abs_ms": 14.0, "sd_ms": 17.0},
                                 "bars": bars}))
    (shorts / "practice-log.jsonl").write_text("\n".join(lines) + "\n")
    # three Takes: one with its mastered sound, one with the Rig Print and Record Print, one guitar only
    folder = shorts / "takes" / "as-i-am-solo"
    s_full = {**cur, "id": sid}
    for n, stamp, kind in ((1, "20261210-190500", "preview"), (2, "20261210-192000", "heard"), (3, "20261210-193500", "guitar")):
        d = folder / stamp
        d.mkdir(parents=True, exist_ok=True)
        files = []
        if kind == "preview":
            wav(d / "preview.wav", 30.0, 220.0, float32=False, seed=n)
        wav(d / "Rig Print-1.wav", 30.0, 110.0, seed=n)
        files.append("Rig Print-1.wav")
        if kind != "guitar":
            wav(d / "Record Print-1.wav", 30.0, 330.0, seed=n + 10)
            files.append("Record Print-1.wav")
        (d / "take.json").write_text(json.dumps({"take": n, "section": s_full, "recorded": f"2026-12-10 19:{5 + 15 * (n - 1):02d}:00",
                                                 "audio": files, "angles": {}, "dropped": [], "keeper": n == 1}, indent=1))
    keeper = folder / "keeper"
    if not keeper.is_symlink():
        keeper.symlink_to("20261210-190500")
    return shorts / "section.json"


if __name__ == "__main__":
    print(build(sys.argv[1]))
