# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""A synthetic Take for render.py (experiments D58): nothing here was played or filmed.

make(home, ...) writes, under `home`:
  records/song.flac                       the "Record" (44.1 kHz): drums + bass + a guitar part
  records/backing/song.no-guitar.flac     its Backing (drums + bass), same timeline
  records/stems/song/guitar.flac          its guitar stem
  shorts/section.json, shorts/angles.json the Section (bpm 120: a bar is 2 s) and the Angles
  shorts/takes/synth-riff/<time>/         the Take: rig-Rig_Print-1.wav (stereo), rig-DI-1.wav (mono),
                                          rig-Record_Print-1.wav (the Record from the cue, `lat` s
                                          into the Take), one file per Angle and take.json
The guitar plays, per two-bar phrase of the Short: chords, fast 16ths, steady picked 8ths, chords
(so the edit should go wide, fretboard, picking, wide). Each Angle is a solid colour (fretboard
red, picking blue, wide green) that flashes white for one frame at Short times 0.5, 1.5, 2.5 ...;
its audio is a "room mic": headphone bleed of the Record Print, the strings (the DI, brightened)
and noise, starting at Take time `offsets[name]` (negative: the camera started before the rig).
Phones are H.264 + AAC in MPEG-TS at 60 fps, portrait; the BRIO is MJPEG + FLAC in Matroska at 30
fps, landscape (the render crops it to 9:16).

  uv run experiments/d58/synth_take.py DIR     make one in DIR and print its truths (JSON)
"""

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

SR = 48000
COLORS = {"fretboard": "red", "picking": "blue", "wide": "green"}
OFFSETS = {"fretboard": -0.37, "picking": 0.21, "wide": -1.05}


def _write(path, x, rate=SR, out_rate=None, codec=None):
    x = np.ascontiguousarray(x, dtype="<f4")
    ch = 1 if x.ndim == 1 else x.shape[1]
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(rate), "-ac", str(ch), "-i", "-"]
    if out_rate:
        cmd += ["-ar", str(out_rate)]
    cmd += ["-c:a", codec] if codec else []
    subprocess.run([*cmd, str(path)], input=x.tobytes(), check=True, capture_output=True)
    return Path(path)


def _pluck(f, seconds, decay, rate=SR):
    t = np.arange(int(seconds * rate)) / rate
    tone = sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 7))
    return (tone * np.exp(-t / decay) * np.minimum(1, t / 0.002)).astype(np.float32)


def _add(x, i, y):
    j = min(len(x), i + len(y))
    if i < len(x):
        x[i:j] += y[: j - i]


def music(seconds, bpm, first_note, plan, seed=58, rate=SR):
    """-> (backing stereo, guitar mono) of a song: drums + bass, and a guitar playing `plan`
    (one mode per bar from first_note; chords before and after)."""
    rng = np.random.default_rng(seed)
    n, beat = int(seconds * rate), 60.0 / bpm
    drums, bass, gtr = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, np.float32)
    tt = np.arange(int(0.3 * rate)) / rate
    kick = (0.8 * np.sin(2 * np.pi * 55 * tt) * np.exp(-tt / 0.12)).astype(np.float32)
    for k in range(int(seconds / beat) + 1):
        i = int(k * beat * rate)
        _add(drums, i, kick if k % 2 == 0 else (0.4 * rng.normal(size=len(tt)) * np.exp(-tt / 0.08)).astype(np.float32))
        for h in (0, 1):
            _add(drums, i + int(h * beat / 2 * rate), (0.06 * rng.normal(size=2400) * np.exp(-np.arange(2400) / 600)).astype(np.float32))
    roots = [41.2, 49.0, 55.0, 36.7]
    scale = [164.8, 185.0, 196.0, 220.0, 246.9, 261.6, 293.7, 329.6]
    bar = 4 * beat
    for b in range(int(seconds / bar) + 1):
        f = roots[b % 4]
        for e in range(8):
            _add(bass, int((b * bar + e * beat / 2) * rate), 0.25 * _pluck(f, beat / 2, 0.2)[: int(beat / 2 * rate)] / 1.5)
        idx = int(round((b * bar - first_note) / bar))
        mode = plan[idx] if 0 <= idx < len(plan) else "chord"
        t0 = b * bar
        if mode == "chord":
            chord = sum(_pluck(f * m, bar, 0.9) for m in (4, 6, 8)) / 3
            _add(gtr, int(t0 * rate), 0.5 * chord)
        elif mode == "fast":
            for s in range(16):
                _add(gtr, int((t0 + s * beat / 4) * rate), 0.35 * _pluck(rng.choice(scale) * 2, beat / 4, 0.05))
        elif mode == "pick":
            for s in range(8):
                _add(gtr, int((t0 + s * beat / 2) * rate), 0.4 * _pluck(f * 4, beat / 2, 0.08))
    backing = np.stack([drums + bass, 0.9 * drums + bass], axis=1)
    return backing, gtr


def _video(path, name, kind, seconds, flashes, size, rate, audio_wav):
    """A solid colour, white for one frame at each flash time (file time), muxed with its audio."""
    fps = 30 if kind == "v4l2" else 60
    w, h = (size[1], size[0]) if kind == "v4l2" else size  # the BRIO is landscape
    cond = "+".join(f"between(t,{f:.5f},{f + 1 / fps - 1e-4:.5f})" for f in flashes if f >= 0)
    vf = f"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='{cond or 0}'"
    src = ["-f", "lavfi", "-i", f"color=c={COLORS.get(name, 'gray')}:s={w}x{h}:r={fps}:d={seconds:.4f}"]
    if kind == "v4l2":
        codecs = ["-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj420p", "-c:a", "flac"]
    else:
        codecs = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-f", "mpegts"]
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *src, "-i", str(audio_wav), "-vf", vf,
                    "-map", "0:v", "-map", "1:a", *codecs, "-shortest", str(path)], check=True, capture_output=True)
    return path


def make(home, short_s=16.0, bpm=120.0, run_in=4.0, lat=0.123, offsets=None, angles=("fretboard", "picking", "wide"),
         dropped=(), size=(108, 192), plan=None, record_guitar_db=-4.0, noise_db=-38.0, seed=58):
    """Write a synthetic song, Section and Take under `home`. -> truths: {"take", "section", "records",
    "lat", "offsets", "short_s", "first_note", "plan", ...}."""
    home = Path(home)
    offsets = {**OFFSETS, **(offsets or {})}
    records, shorts = home / "records", home / "shorts"
    for p in (records / "backing", records / "stems" / "song", shorts):
        p.mkdir(parents=True, exist_ok=True)
    bar = 240.0 / bpm
    cue = 10.0
    first = cue + run_in
    end = first + short_s
    n_bars = int(round(short_s / bar))
    plan = plan or (["chord"] * 2 + ["fast"] * 2 + ["pick"] * 2 + ["chord"] * (n_bars - 6) if n_bars >= 8 else ["chord"] * n_bars)
    backing, gtr = music(end + 2.0, bpm, first, plan, seed)
    # the Record's guitar sits record_guitar_db (LUFS-ish: RMS) against the Backing
    rms = lambda x: float(np.sqrt(np.mean(np.asarray(x, np.float64) ** 2)) + 1e-12)  # noqa: E731
    seg = slice(int(first * SR), int(end * SR))
    g = rms(backing[seg]) / rms(gtr[seg]) * 10 ** (record_guitar_db / 20)
    stem = gtr * g
    record = backing + stem[:, None]
    record *= 0.5 / np.max(np.abs(record))
    scale = 0.5 / np.max(np.abs(backing + stem[:, None]))
    _write(records / "song.flac", record, out_rate=44100, codec="flac")
    _write(records / "backing" / "song.no-guitar.flac", backing * scale, out_rate=44100, codec="flac")
    _write(records / "stems" / "song" / "guitar.flac", np.stack([stem, stem], 1) * scale, out_rate=44100, codec="flac")
    section = {"name": "Synth riff", "record": str(records / "song.flac"), "cue": cue, "first_note": first, "end": end,
               "backing_record": str(records / "backing" / "song.no-guitar.flac"), "backing": {"remove": ["guitar"]},
               "bpm": bpm, "id": "song-synth-riff", "order": 1}
    (shorts / "section.json").write_text(json.dumps(section, indent=1))
    (shorts / "angles.json").write_text(json.dumps(
        [{"name": a, "kind": "v4l2" if a == "wide" else "srt", **({"port": 9001 + i} if a != "wide" else {"device": "/dev/null"})}
         for i, a in enumerate(angles)], indent=1))
    take = shorts / "takes" / "synth-riff" / time.strftime("%Y%m%d-%H%M%S")
    take.mkdir(parents=True)
    # the Take: song time s sits at Take time s - cue + lat
    take_len = end - cue + lat + 0.3
    n = int(take_len * SR)
    song_at = lambda x: np.concatenate([np.zeros((int(lat * SR),) + x.shape[1:], np.float32),  # noqa: E731
                                        x[int(cue * SR):]])[:n]
    pad = lambda x: np.concatenate([x, np.zeros((n - len(x),) + x.shape[1:], np.float32)]) if len(x) < n else x  # noqa: E731
    di = pad(song_at(gtr * 0.6))
    rig = np.tanh(4 * di) * 0.35
    rig = np.stack([rig, np.concatenate([np.zeros(14, np.float32), rig[:-14]])], axis=1)
    rp = pad(song_at(record * 0.7))
    _write(take / "rig-Rig_Print-1.wav", rig)
    _write(take / "rig-DI-1.wav", di)
    _write(take / "rig-Record_Print-1.wav", rp)
    rng = np.random.default_rng(seed + 1)
    room = 0.25 * rp.mean(axis=1) + 0.5 * np.concatenate([[0], np.diff(di)]) * 4 + 0.05 * rig[:, 0]
    files, truth_off = {}, {}
    for a in angles:
        off = offsets[a]
        kind = "v4l2" if a == "wide" else "srt"
        seconds = take_len + 0.5 - off
        m = int(seconds * SR)
        audio = np.zeros(m, np.float32)
        i0 = int(round(-off * SR))  # file time tau holds Take time tau + off
        src = room[max(0, -i0) if i0 < 0 else 0:]
        j = max(0, i0)
        audio[j: j + len(src)] = src[: m - j]
        audio += (10 ** (noise_db / 20) * rng.normal(size=m)).astype(np.float32)
        wav = _write(take / f".{a}.wav", np.stack([audio, audio], 1))
        flashes = [first - cue + lat + 0.5 + k - off for k in range(int(short_s))]
        f = _video(take / (f"{a}.mkv" if kind == "v4l2" else f"{a}.ts"), a, kind, seconds, flashes, size, SR, wav)
        wav.unlink()
        files[a] = f.name
        truth_off[a] = off
    info = {"take": 1, "section": section, "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
            "audio": ["rig-DI-1.wav", "rig-Record_Print-1.wav", "rig-Rig_Print-1.wav"],
            "angles": files, "dropped": list(dropped), "keeper": True}
    (take / "take.json").write_text(json.dumps(info, indent=1) + "\n")
    (take.parent / "keeper").symlink_to(take.name)
    return {"take": str(take), "section": section, "records": str(records), "shorts": str(shorts), "lat": lat,
            "offsets": truth_off, "short_s": short_s, "first_note": first, "cue": cue, "plan": plan,
            "record_guitar_db": record_guitar_db, "take_seconds": take_len}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(make(sys.argv[1]), indent=1))
