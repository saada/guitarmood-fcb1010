# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Render: a kept Take becomes its Short (1080x1920, 60 fps, mastered), with nobody editing
(the Shorts plan in ~/Projects/shorts docs/plan.md, experiments D58).

A Take is a folder takes/<section>/<time>/ beside the Section (practice.py, experiments D55): its
take.json, the rig's WAVs hard-linked from the session (Qtractor names them after the track,
e.g. rig-Rig_Print-1.wav: "Rig Print" stereo, "DI" mono, "Record Print" the song as the owner
heard it, all sample-aligned) and one file per Angle (angles.py).

The sound of the Short: the Backing (the Record without its guitars) + the Rig Print + a Dry Blend
of the DI DRY_BLEND_DB under it. The guitar sits OVER_RECORD_DB over where the Record had it (its
guitar stem against the Backing, over the Section), and the whole is mastered to TARGET_LUFS with
its true peak under CEILING_DBTP (a gain, then a limiter at 4x the rate).
Timing: the Short runs from the Section's first note to its end. The Record Print, cross-correlated
with the Record, says where song time sits in the Take; each Angle's own audio, cross-correlated
with the Take's Record Print, Rig Print and DI, says where the Angle sits (cameras start hundreds of
ms apart). The edit cuts on phrases (bars from studio_analysis, else the Section's bpm) every
3-6 s: the Fretboard Angle for fast runs, the Picking Angle for picked riffs, the Wide Angle for the
first and last phrase and for sustained chords. No on-screen text.

Encoding waits for the rig to close, like Demucs: a render is a "render" job of studio.py's queue,
and its encode is paused (SIGSTOP) while Qtractor runs. Out: <take>/short.mp4, short.json (the
report) and thumb.jpg (the loudest moment, from the Wide or Fretboard Angle); then, in the same job,
qc.py checks the Short and writes qc.json (D77). take.json "skip": [Angle names] leaves Angles out.

  uv run render.py takes [SECTION]      the Takes (newest first), their Shorts and jobs
  uv run render.py render TAKE_DIR      queue the Take's Short (made while the rig is closed)
  uv run render.py now TAKE_DIR         render in the foreground (testing; still waits for the rig)
  uv run render.py preview TAKE_DIR     the Short's mastered audio only -> <take>/preview.wav
  uv run render.py keep|delete TAKE_DIR make the Take the Section's keeper / delete it
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice  # noqa: E402
import studio  # noqa: E402

NICE = ["nice", "-n", "19"]  # every ffmpeg here: the rig may be playing
SR = 48000  # the rig's rate: every part is decoded to it
SIZE = (1080, 1920)  # tests make it smaller
FPS = 60
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
AAC = ["-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
TARGET_LUFS, CEILING_DBTP = -14.0, -1.0
LIMIT_DBFS = -1.5  # the limiter's ceiling at 4x the rate: true peak lands under CEILING_DBTP
DRY_BLEND_DB = -18.0  # the DI's loudness under the Rig Print's
OVER_RECORD_DB = 3.0  # the guitar over where the Record had it, against the Backing
RECORD_RATIO_FALLBACK_DB = -3.0  # guitar vs Backing when the song has no guitar stem
LONGEST_S, LONG_S, SHORT_S = 59.5, 55.0, 25.0  # refuse over LONGEST_S (60 s blocks a claimed Short); warn outside
PHRASE_MIN_S, PHRASE_MAX_S, PHRASE_S = 3.0, 6.0, 4.5
MAX_SHOT_S = 9.0  # the same Angle no longer than this when another one is there
FAST_ONSETS, SLOW_ONSETS, STEADY = 6.0, 2.0, 0.6  # DI onsets per second; steadiness 0-1
SYNC_SR, SYNC_MAX_LAG_S, SYNC_MIN_CONF = 16000, 10.0, 8.0  # confidence: correlation peak in noise sigmas
RECORD_WINDOW_S, RECORD_MAX_LAG_S = 20.0, 3.0
ROLES = ("fretboard", "picking", "wide")
PREFER = {"fretboard": ("fretboard", "picking", "wide"), "picking": ("picking", "fretboard", "wide"),
          "wide": ("wide", "fretboard", "picking")}


class RenderError(Exception):
    pass


# ---------------------------------------------------------------- Takes
def takes_dir():
    return practice.SECTION.with_name("takes")


def _info(take_dir):
    return json.loads((Path(take_dir) / "take.json").read_text())


def _write_info(take_dir, info):
    path = Path(take_dir) / "take.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(info, indent=1) + "\n")
    tmp.replace(path)


def _words(name):
    return " " + re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() + " "


def audio_files(take_dir, names=None):
    """The Take's rig WAVs by part, matched by track name whatever Qtractor prefixed or numbered
    ("rig-Rig_Print-1.wav", "Rig Print-1.wav"). -> {"rig", "di", "record"}: path or None."""
    take_dir = Path(take_dir)
    names = names if names is not None else [f.name for f in take_dir.glob("*.wav")]
    out = {"rig": None, "di": None, "record": None}
    for n in sorted(names):
        f = take_dir / n
        if not f.is_file():
            continue
        w = _words(Path(n).stem)
        kind = "record" if " record print " in w else "rig" if " rig print " in w else "di" if " di " in w else None
        if kind and out[kind] is None:
            out[kind] = str(f)
    return out


def wav_seconds(path):
    """A WAV's length from its header (float or PCM, a file Qtractor is still writing too)."""
    path = Path(path)
    with path.open("rb") as f:
        head = f.read(12)
        if head[:4] not in (b"RIFF", b"RF64") or head[8:12] != b"WAVE":
            raise ValueError(f"not a WAV: {path}")
        rate = block = None
        while len(chunk := f.read(8)) == 8:
            cid, size = chunk[:4], int.from_bytes(chunk[4:], "little")
            if cid == b"fmt ":
                fmt = f.read(size + (size & 1))
                rate, block = int.from_bytes(fmt[4:8], "little"), int.from_bytes(fmt[12:14], "little")
            elif cid == b"data":
                if size in (0, 0xFFFFFFFF):
                    size = path.stat().st_size - f.tell()
                if not rate or not block:
                    break
                return size / (rate * block)
            else:
                f.seek(size + (size & 1), 1)
    raise ValueError(f"no audio in {path}")


def _seconds(path):
    try:
        return wav_seconds(path)
    except (OSError, ValueError):
        return probe(path)["duration"]


def job_id(take_dir):
    d = Path(take_dir)
    return f"render--{d.parent.name}--{d.name}"  # a song id never has "--" (studio.slug)


def _describe(d):
    info = _info(d)
    s = info.get("section") or {}
    audio = audio_files(d, info.get("audio"))
    keeper = d.parent / "keeper"
    try:
        current = keeper.is_symlink() and keeper.resolve() == d.resolve()
    except OSError:
        current = False
    seconds = None
    for p in (audio["rig"], audio["record"], audio["di"]):
        if p:
            try:
                seconds = round(_seconds(p), 2)
                break
            except (OSError, ValueError, RenderError):
                pass
    if seconds is None and "end" in s and "cue" in s:
        seconds = round(float(s["end"]) - float(s["cue"]), 2)
    short, thumb, report = d / "short.mp4", d / "thumb.jpg", None
    try:
        report = json.loads((d / "short.json").read_text())
    except (OSError, ValueError):
        pass
    return {"section": s.get("id") or d.parent.name, "name": s.get("name") or d.parent.name, "dir": str(d),
            "take": info.get("take"), "recorded": info.get("recorded", ""), "keeper": bool(info.get("keeper")),
            "is_current_keeper": bool(current),
            "angles": {k: (str(d / v) if v and (d / v).is_file() else None) for k, v in (info.get("angles") or {}).items()},
            "dropped": list(info.get("dropped") or []), "audio": audio,
            "short": str(short) if short.is_file() else None, "thumb": str(thumb) if thumb.is_file() else None,
            "report": report, "job": studio.job(job_id(d)), "seconds": seconds}


def takes(section_id=None):
    """Every Take (newest first), or one Section's (its id, or its takes/ folder name)."""
    root = takes_dir()
    out = []
    for f in root.glob("*/*/take.json") if root.is_dir() else []:
        d = f.parent
        if d.is_symlink():  # `keeper`
            continue
        try:
            t = _describe(d)
        except (OSError, ValueError):
            continue
        if section_id and section_id not in (t["section"], d.parent.name):
            continue
        out.append(t)
    return sorted(out, key=lambda t: (t["recorded"], Path(t["dir"]).name), reverse=True)


def _take_dir(take_dir):
    d = Path(take_dir).expanduser()
    d = d.parent / os.readlink(d) if d.is_symlink() else d
    if not (d / "take.json").is_file():
        raise RenderError(f"not a Take (no take.json): {d}")
    return d


def _point_keeper(section_dir, take_name):
    link, tmp = section_dir / "keeper", section_dir / ".keeper.tmp"
    if take_name is None:
        link.unlink(missing_ok=True)
        return
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(take_name)
    tmp.replace(link)


def keep(take_dir):
    """Make the Take its Section's keeper (take.json keeper=true, and `keeper` points here). -> the Take."""
    d = _take_dir(take_dir)
    info = _info(d)
    info["keeper"] = True
    _write_info(d, info)
    _point_keeper(d.parent, d.name)
    return _describe(d)


def delete(take_dir):
    """Remove a Take (and its queued render). If it was the keeper, `keeper` points at the newest
    other kept Take, or goes."""
    d = _take_dir(take_dir)
    if d.resolve().parent.parent != takes_dir().resolve():
        raise RenderError(f"not a Take under {takes_dir()}: {d}")
    link = d.parent / "keeper"
    was = link.is_symlink() and link.resolve() == d.resolve()
    (studio.queue_dir() / f"{job_id(d)}.json").unlink(missing_ok=True)
    shutil.rmtree(d)
    if was:
        kept = [t for t in takes() if Path(t["dir"]).parent == d.parent and t["keeper"]]
        _point_keeper(d.parent, Path(kept[0]["dir"]).name if kept else None)


def queue_render(take_dir, spawn=None):
    """Queue the Take's Short (studio's queue, kind "render"; the same Take again replaces a
    finished or failed job). -> the job."""
    d = _take_dir(take_dir)
    s = _info(d).get("section") or {}
    return studio.queue_job(job_id(d), "render", spawn, take=str(d), name=f"{s.get('name', d.parent.name)} · {d.name}")


# ---------------------------------------------------------------- media
def probe(path):
    """-> {"duration", "start", "video": {...} or None, "audio": {...} or None} (times in s; a
    stream's "start" is relative to the file's start, where ffmpeg's -ss counts from)."""
    out = subprocess.run([*NICE, "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, timeout=60)
    try:
        j = json.loads(out.stdout)
        fmt = j["format"]
    except (ValueError, KeyError):
        raise RenderError(f"ffprobe can't read {Path(path).name}") from None
    start = float(fmt.get("start_time") or 0)
    res = {"duration": float(fmt.get("duration") or 0), "start": start, "video": None, "audio": None}
    for st in j.get("streams", []):
        kind = st.get("codec_type")
        if kind not in ("video", "audio") or res[kind]:
            continue
        s0 = float(st.get("start_time") or start) - start
        dur = float(st.get("duration") or 0) or res["duration"] - s0
        info = {"codec": st.get("codec_name"), "start": s0, "end": s0 + dur}
        if kind == "video":
            rot = 0
            for sd in st.get("side_data_list") or []:
                if "rotation" in sd:
                    rot = int(round(float(sd["rotation"]))) % 360
            fr = st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"
            n, dnm = (fr.split("/") + ["1"])[:2]
            info.update(width=int(st["width"]), height=int(st["height"]), rotation=rot,
                        fps=float(n) / float(dnm) if float(dnm) else 0.0)
        res[kind] = info
    return res


def decode(path, start=0.0, duration=None, channels=2, rate=SR):
    """Audio of a file (from `start` s for `duration` s) as float32 (n, channels)."""
    import numpy as np
    cmd = [*NICE, "ffmpeg", "-v", "error", "-nostdin"]
    if start > 0:
        cmd += ["-ss", f"{start:.6f}"]
    cmd += ["-i", str(path)]
    if duration is not None:
        cmd += ["-t", f"{duration:.6f}"]
    cmd += ["-vn", "-map", "0:a:0", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=600)
    if r.returncode:
        raise RenderError(f"can't decode {Path(path).name}: {r.stderr.decode(errors='replace').strip()[-200:]}")
    x = np.frombuffer(r.stdout, dtype="<f4").reshape(-1, channels)
    if duration is not None:
        n = int(round(duration * rate))
        x = x[:n] if len(x) >= n else np.vstack([x, np.zeros((n - len(x), channels), np.float32)])
    return x


def write_wav(path, x, rate=SR, codec="pcm_f32le"):
    import numpy as np
    x = np.ascontiguousarray(x, dtype="<f4")
    ch = 1 if x.ndim == 1 else x.shape[1]
    subprocess.run([*NICE, "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(rate), "-ac", str(ch), "-i", "-",
                    "-c:a", codec, str(path)], input=x.tobytes(), check=True, capture_output=True, timeout=600)
    return Path(path)


def loudness(x=None, path=None, rate=SR):
    """-> (integrated LUFS, true peak dBTP) of an array (n, ch) or a file (ffmpeg's ebur128).
    Silence is (-inf, -inf)."""
    cmd = [*NICE, "ffmpeg", "-hide_banner", "-nostats", "-nostdin"]
    data = None
    if path is not None:
        cmd += ["-i", str(path)]
    else:
        import numpy as np
        x = np.ascontiguousarray(x, dtype="<f4")
        ch = 1 if x.ndim == 1 else x.shape[1]
        cmd += ["-f", "f32le", "-ar", str(rate), "-ac", str(ch), "-i", "-"]
        data = x.tobytes()
    cmd += ["-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]
    err = subprocess.run(cmd, input=data, capture_output=True, timeout=600).stderr.decode(errors="replace")
    i = re.findall(r"I:\s+(-?[\d.]+|-inf|nan) LUFS", err)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", err)
    if not i or not p:
        raise RenderError("ebur128 measured nothing")
    val = lambda v: float("-inf") if v in ("-inf", "nan") else float(v)  # noqa: E731
    return val(i[-1]), val(p[-1])


def db(x):
    return 10 ** (x / 20)


# ---------------------------------------------------------------- sync
def xcorr(sig, ref, rate, max_lag):
    """Where ref's content sits in sig: sig(t) ~ ref(t - lag). GCC with partial whitening (PHAT-0.8),
    which keeps the peak sharp through a room mic's colouring. -> (lag s, confidence in noise sigmas)."""
    import numpy as np
    sig = np.asarray(sig, np.float64) - np.mean(sig)
    ref = np.asarray(ref, np.float64) - np.mean(ref)
    n = len(sig) + len(ref)
    nfft = 1 << (n - 1).bit_length()
    x = np.fft.rfft(sig, nfft) * np.conj(np.fft.rfft(ref, nfft))
    x /= np.abs(x) ** 0.8 + 1e-12
    cc = np.fft.irfft(x, nfft)
    m = min(int(max_lag * rate), nfft // 2 - 1)
    cc = np.concatenate([cc[-m:], cc[: m + 1]])  # lags -m..m
    i = int(np.argmax(cc))
    frac = 0.0
    if 0 < i < len(cc) - 1:  # parabolic peak
        a, b, c = cc[i - 1], cc[i], cc[i + 1]
        den = a - 2 * b + c
        frac = 0.5 * (a - c) / den if den else 0.0
    guard = max(1, int(0.02 * rate))
    rest = np.concatenate([cc[: max(0, i - guard)], cc[i + guard:]])
    conf = (cc[i] - np.median(rest)) / (np.std(rest) + 1e-12) if len(rest) else 0.0
    return (i - m + frac) / rate, float(conf)


def record_offset(record_print, record, cue, rate=SR):
    """Take time of song time `cue`: where the Record sits in the Record Print. -> (s, confidence)."""
    rp = decode(record_print, 0, RECORD_WINDOW_S + RECORD_MAX_LAG_S, 1, rate)[:, 0]
    rec = decode(record, cue, RECORD_WINDOW_S, 1, rate)[:, 0]
    return xcorr(rp, rec, rate, RECORD_MAX_LAG_S)


def sync_angle(path, refs, take_len, rate=SYNC_SR):
    """An Angle's place in the Take from its own audio, against each reference ({name: mono array
    at `rate`, Take time 0 at sample 0}); the most confident wins. -> {"offset": Take time of the
    file's time 0, "confidence", "ref"}, or None (no audio)."""
    p = probe(path)
    if not p["audio"]:
        return None
    sig = decode(path, 0, None, 1, rate)[:, 0]
    best = None
    for name, ref in refs.items():
        lag, conf = xcorr(sig, ref, rate, SYNC_MAX_LAG_S)
        if best is None or conf > best["confidence"]:
            # audio time tau = Take time (tau - lag); file time = audio time + the audio's start
            best = {"offset": round(-lag - p["audio"]["start"], 4), "confidence": round(conf, 1), "ref": name}
    return best


# ---------------------------------------------------------------- the edit
def onsets(x, rate=SR):
    """Note onsets of a mono signal (spectral flux, adaptive threshold). -> times in s."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    hop, win = rate // 100, 2048
    if len(x) < win:
        return np.zeros(0)
    frames = sliding_window_view(np.asarray(x, np.float32), win)[::hop]
    mag = np.log1p(100 * np.abs(np.fft.rfft(frames * np.hanning(win).astype(np.float32), axis=1)))
    flux = np.concatenate([[0.0], np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)])
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1))
    loud = rms > rms.max() * db(-40) if rms.max() > 0 else np.zeros(len(rms), bool)
    k = 25
    padded = np.pad(flux, k, mode="edge")
    med = np.median(sliding_window_view(padded, 2 * k + 1), axis=1)[: len(flux)]
    thr = med + 0.3 * np.std(flux)
    peak = np.zeros(len(flux), bool)
    for i in range(3, len(flux) - 3):
        peak[i] = flux[i] == flux[i - 3: i + 4].max() and flux[i] > thr[i] and loud[i]
    times, last = [], -1.0
    for i in np.flatnonzero(peak):
        t = (i * hop + win / 2) / rate
        if t - last >= 0.04:
            times.append(t)
            last = t
    return np.array(times)


def phrases(downbeats, start, end):
    """Phrase bounds on downbeats, each about PHRASE_S long (a power-of-two number of bars when one
    fits PHRASE_MIN_S-PHRASE_MAX_S). Times in Short time. -> [(a, b), ...] covering [start, end]."""
    import numpy as np
    db_ = np.sort(np.asarray(downbeats, float))
    bar = float(np.median(np.diff(db_))) if len(db_) > 2 else 0.0
    if bar <= 0:
        n = max(1, int(round((end - start) / PHRASE_S)))
        edges = list(np.linspace(start, end, n + 1))
        return list(zip(edges[:-1], edges[1:]))
    fits = [k for k in (1, 2, 4, 8, 16) if PHRASE_MIN_S <= k * bar <= PHRASE_MAX_S]
    k = min(fits, key=lambda k: abs(k * bar - PHRASE_S)) if fits else max(1, int(round(PHRASE_S / bar)))
    anchor = int(np.argmin(np.abs(db_ - start)))  # the bar the Short starts on
    cuts = [t for t in db_[anchor + k:: k] if start + PHRASE_MIN_S - 0.25 <= t <= end - PHRASE_MIN_S + 0.25]
    edges = [start, *cuts, end]
    return list(zip(edges[:-1], edges[1:]))


def role_for(p, i, n):
    """Which Angle a phrase wants: Wide for the first and last phrase and slow/sustained playing,
    Fretboard for fast runs, Picking for steady picked riffs."""
    if i == 0 or i == n - 1:
        return "wide"
    if p["density"] >= FAST_ONSETS:
        return "fretboard"
    if p["density"] >= SLOW_ONSETS:
        return "picking" if p.get("steady", 0) >= STEADY else "fretboard"
    return "wide"


def cut_list(phrase_features, angles, max_shot=MAX_SHOT_S):
    """The edit, a pure function. phrase_features: [{"start", "end", "density", "steady", ...}] in
    order (Short time); angles: [{"name", "role", "start", "end"}], what each usable Angle covers
    (Short time; dropped Angles left out). -> [(start, end, angle name)], one per shot."""
    if not phrase_features or not angles:
        return []
    start, end = phrase_features[0]["start"], phrase_features[-1]["end"]
    if len(angles) == 1:
        return [(start, end, angles[0]["name"])]
    tol, out, n = 1.0 / FPS, [], len(phrase_features)
    for i, p in enumerate(phrase_features):
        role = p.get("role") or role_for(p, i, n)
        cover = [a for a in angles if a["start"] <= p["start"] + tol and a["end"] >= p["end"] - tol]
        if not cover:  # none covers it all: the one that covers the most
            overlap = lambda a: min(a["end"], p["end"]) - max(a["start"], p["start"])  # noqa: E731
            cover = [max(angles, key=overlap)]
        rank = lambda a: (PREFER[role].index(a["role"]) if a["role"] in PREFER[role] else 3, a["name"])  # noqa: E731
        ranked = sorted(cover, key=rank)
        pick = ranked[0]
        if out and out[-1][2] == pick["name"] and p["end"] - out[-1][0] > max_shot and len(ranked) > 1:
            pick = ranked[1]  # a long shot: cut to the next best Angle
        if out and out[-1][2] == pick["name"]:
            out[-1] = (out[-1][0], p["end"], pick["name"])
        else:
            out.append((p["start"], p["end"], pick["name"]))
    return out


def phrase_features(bounds, di, rate=SR):
    """Per phrase: DI onsets per second, steadiness (1 - the spread of the gaps between onsets),
    level (dB under the Short's loudest phrase). -> [{"start", "end", "density", "steady", "level_db"}]."""
    import numpy as np
    on = onsets(di, rate)
    out = []
    for a, b in bounds:
        seg = di[int(a * rate): int(b * rate)]
        inside = on[(on >= a) & (on < b)]
        gaps = np.diff(inside)
        steady = float(max(0.0, 1 - np.std(gaps) / np.mean(gaps))) if len(gaps) >= 3 else 0.0
        rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))) if len(seg) else 0.0
        out.append({"start": round(a, 4), "end": round(b, 4), "density": round(len(inside) / max(b - a, 1e-6), 2),
                    "steady": round(steady, 2), "level_db": 20 * np.log10(rms + 1e-9)})
    top = max((p["level_db"] for p in out), default=0.0)
    for p in out:
        p["level_db"] = round(p["level_db"] - top, 1)
    return out


def bar_grid(section, song_start, duration):
    """Downbeats in Short time: studio_analysis's for the Record, else the Section's bpm counted
    from its first note, else none. -> (times, source).
    The studio snaps a Section's first note to a bar, and librosa's guess at which beat is "1" can
    be a beat or two off (D58), so a first note on one of the song's beats sets the bar's phase:
    every 4th beat from it."""
    import numpy as np
    first = float(section.get("first_note", section["cue"])) - song_start
    try:
        import studio_analysis
        f = studio_analysis.features(Path(section["record"]).stem)
        t, source = np.asarray(f["downbeats"], float) - song_start, "studio_analysis"
        beats = np.asarray(f.get("beats", []), float) - song_start
        if len(beats) > 8:
            i = int(np.argmin(np.abs(beats - first)))
            if abs(beats[i] - first) < 0.15:
                t, source = beats[i % 4:: 4], "studio_analysis, bar 1 on the first note"
        t = t[(t > -4) & (t < duration + 4)]
        if len(t) > 2:
            return t, source
    except Exception:  # noqa: BLE001 - no librosa, not a studio song: the bpm will do
        pass
    if section.get("bpm"):
        bar = 240.0 / float(section["bpm"])
        return first + bar * np.arange(-2, int(duration / bar) + 3), "bpm"
    return np.zeros(0), "none"


# ---------------------------------------------------------------- the sound
def _backing_of(s):
    p = s.get("backing_record")
    if p and Path(p).is_file():
        return Path(p)
    try:
        p = studio.backing_path(Path(s["record"]).stem, studio.section_remove(s))
    except KeyError:
        p = None
    if p and p.is_file():
        return p
    raise RenderError("the Section has no Backing yet (studio.py queue its song)")


def _timeline(d, info, warnings):
    """Where the Short sits in the Take. -> dict with the Take times and song times."""
    s = info["section"]
    audio = audio_files(d, info.get("audio"))
    if not audio["rig"]:
        raise RenderError("the Take has no Rig Print")
    cue, end = float(s["cue"]), float(s["end"])
    first = float(s.get("first_note", cue))
    lat, conf = 0.0, 0.0
    if audio["record"]:
        lat, conf = record_offset(audio["record"], s["record"], cue)
        if conf < SYNC_MIN_CONF:
            warnings.append(f"the Record Print barely matches the Record (confidence {conf:.1f}): timing assumes no latency")
            lat = 0.0
    else:
        warnings.append("no Record Print: song time assumed to start with the Take")
    take_len = _seconds(audio["rig"])
    t0 = max(0.0, first - cue + lat)
    t1 = min(end - cue + lat, take_len)
    if end - cue + lat > take_len + 1.0 / FPS:
        warnings.append(f"the Take stopped {end - cue + lat - take_len:.1f} s before the Section's end")
    frames = int(round((t1 - t0) * FPS))
    if frames <= 0:
        raise RenderError("the Take ends before the Section's first note")
    dur = frames / FPS
    if dur > LONGEST_S:
        raise RenderError(f"the Short would be {dur:.1f} s: over {LONGEST_S} s (a claimed Short over 60 s is blocked)")
    if not SHORT_S <= dur <= LONG_S:
        warnings.append(f"the Short is {dur:.1f} s (aim for {SHORT_S:.0f}-{LONG_S:.0f})")
    return {"audio": audio, "record_offset": round(lat, 5), "record_confidence": round(conf, 1),
            "take_start": round(t0, 5), "duration": dur, "frames": frames, "take_seconds": round(take_len, 3),
            "song_start": round(t0 + cue - lat, 5), "song_id": Path(s["record"]).stem}


def _cache_key(d, info, tl, backing, stem):
    files = [p for p in (*tl["audio"].values(), backing, stem, info["section"].get("record")) if p]
    stats = [(str(p), Path(p).stat().st_mtime_ns, Path(p).stat().st_size) for p in files if Path(p).is_file()]
    consts = [SR, TARGET_LUFS, LIMIT_DBFS, DRY_BLEND_DB, OVER_RECORD_DB, RECORD_RATIO_FALLBACK_DB, tl["take_start"], tl["duration"]]
    return json.dumps([stats, consts])


def _master(mix, work, rate=SR):
    """Gain to TARGET_LUFS, then a limiter at 4x the rate to LIMIT_DBFS; one correction pass for what
    the limiter took. -> (path of the mastered WAV, its LUFS, its true peak, the gain used)."""
    src = write_wav(work / "mix.wav", mix, rate)
    lufs, _ = loudness(mix, rate=rate)
    if lufs == float("-inf"):
        raise RenderError("the mix is silent")
    gain, out = TARGET_LUFS - lufs, work / "master.wav"
    for _ in range(3):
        chain = (f"volume={gain:.3f}dB,aresample={rate * 4},"
                 f"alimiter=limit={db(LIMIT_DBFS):.5f}:level=disabled:attack=2:release=60:asc=1,aresample={rate}")
        subprocess.run([*NICE, "ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-af", chain, "-c:a", "pcm_f32le",
                        str(out)], check=True, capture_output=True, timeout=600)
        i, tp = loudness(path=out)
        if abs(i - TARGET_LUFS) <= 0.15:
            break
        gain += TARGET_LUFS - i
    return out, i, tp, gain


def _mix(info, tl, warnings, work):
    """Backing + Rig Print + Dry Blend over the Short, levelled and mastered. -> (master path, report)."""
    import numpy as np
    s = info["section"]
    backing = _backing_of(s)
    stem = studio.stems_dir(tl["song_id"]) / "guitar.flac"
    t0, dur, song0 = tl["take_start"], tl["duration"], tl["song_start"]
    rig = decode(tl["audio"]["rig"], t0, dur, 2)
    di = decode(tl["audio"]["di"], t0, dur, 1)[:, 0] if tl["audio"]["di"] else None
    # a Backing runs studio.stem_lag late against the Record the Take played along to (D60)
    bk = decode(backing, song0 + studio.stem_lag(tl["song_id"]), dur, 2)
    l_bk, _ = loudness(bk)
    l_rig, _ = loudness(rig)
    if l_rig == float("-inf"):
        raise RenderError("the Rig Print is silent over the Section")
    rep = {"backing": str(backing), "backing_lufs": round(l_bk, 2), "rig_print_lufs": round(l_rig, 2)}
    bus = rig.copy()
    if di is not None:
        l_di, _ = loudness(di)
        if l_di > float("-inf"):
            g_dry = l_rig + DRY_BLEND_DB - l_di
            bus += (di * db(g_dry))[:, None]
            rep.update(di_lufs=round(l_di, 2), dry_blend_gain_db=round(g_dry, 2), dry_blend_db=DRY_BLEND_DB)
    else:
        warnings.append("no DI: no Dry Blend")
    l_bus, _ = loudness(bus)
    if stem.is_file():
        l_stem, _ = loudness(decode(stem, song0, dur, 2))
        ratio, source = l_stem - l_bk, "guitar stem"
        rep["record_guitar_lufs"] = round(l_stem, 2)
    else:
        ratio, source = RECORD_RATIO_FALLBACK_DB, "fallback (no guitar stem)"
        warnings.append(f"no guitar stem for {tl['song_id']}: the Record's guitar assumed {RECORD_RATIO_FALLBACK_DB:+.0f} dB under the Backing")
    if not np.isfinite(ratio):
        ratio, source = RECORD_RATIO_FALLBACK_DB, "fallback (silent stem)"
    g_rig = l_bk + ratio + OVER_RECORD_DB - l_bus if np.isfinite(l_bk) else 0.0
    mix = bk + bus * db(g_rig)
    rep.update(record_guitar_vs_backing_db=round(ratio, 2), ratio_source=source, over_record_db=OVER_RECORD_DB,
               guitar_vs_backing_db=round(ratio + OVER_RECORD_DB, 2), rig_gain_db=round(g_rig, 2))
    master, i, tp, gain = _master(mix, work)
    m = decode(master, 0, None, 2)
    mono = m.mean(axis=1, keepdims=True)
    i_mono, _ = loudness(np.hstack([mono, mono]))
    spec = np.abs(np.fft.rfft(mono[:, 0].astype(np.float64))) ** 2
    freqs = np.fft.rfftfreq(len(mono), 1 / SR)
    rep.update(master_gain_db=round(gain, 2), integrated_lufs=round(i, 2), true_peak_dbtp=round(tp, 2),
               mono_sum_drop_db=round(i - i_mono, 2),
               low_end_share=round(float(spec[freqs < 100].sum() / max(spec.sum(), 1e-12)), 4),
               harmonics_for_phones="TODO: not done (plan: harmonics for low end phones can't play)")
    return master, rep


def mix_preview(take_dir):
    """The Short's sound alone (Backing + Rig Print + Dry Blend, trimmed and mastered), cached as
    <take>/preview.wav (with preview.json, its numbers). Cheap: no video. -> its path."""
    return Path(_preview(_take_dir(take_dir))[0])


def _preview(d):
    info = _info(d)
    cached = d / "preview.json"
    try:
        prev = json.loads(cached.read_text())
    except (OSError, ValueError):
        prev = None
    warnings = []
    tl = _timeline(d, info, warnings)
    try:
        backing = _backing_of(info["section"])
    except RenderError:
        backing = None
    key = _cache_key(d, info, tl, backing, studio.stems_dir(tl["song_id"]) / "guitar.flac")
    wav = d / "preview.wav"
    if prev and prev.get("key") == key and wav.is_file():
        return str(wav), prev["timeline"], prev["audio"], prev["warnings"]
    work = Path(tempfile.mkdtemp(prefix=".mix-", dir=d))  # its own: a preview may run beside a render
    try:
        master, rep = _mix(info, tl, warnings, work)
        tmp = work / "preview.wav"
        subprocess.run([*NICE, "ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(master), "-c:a", "pcm_s24le", str(tmp)],
                       check=True, capture_output=True, timeout=300)
        tmp.replace(wav)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    tl_out = {k: v for k, v in tl.items() if k != "audio"}
    cached.write_text(json.dumps({"key": key, "timeline": tl_out, "audio": rep, "warnings": warnings}, indent=1))
    return str(wav), tl_out, rep, warnings


# ---------------------------------------------------------------- the picture
def picture(spec):
    """ffmpeg filters that turn an Angle into the Short's frame, exactly as GuitarMood's CAMERAS
    panel previews it (angles.vertical_filter: its rotate, a 9:16 crop at its crop anchor, scaled)."""
    import angles as angles_mod
    w, h = SIZE
    return angles_mod.vertical_filter(spec, w, h) + ",setsar=1,scale=out_range=tv,format=yuv420p"  # BRIO MJPEG is full range


def _indexed(path, work):
    """A stream copy of an Angle into Matroska (work/<name>.mkv): seeking an MPEG-TS lands where its
    byte estimate says, seconds off (D58), and Matroska's index lands on the keyframe before. Its
    probe, sync and frames all come from this copy, so they share one timeline."""
    out = Path(work) / f"{path.stem}.mkv"
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(path), "-map", "0:v:0",
                    "-map", "0:a:0?", "-c", "copy", str(out)], check=True, capture_output=True, timeout=600)
    return out


def _angles(d, info, tl, warnings, work):
    """Every Angle of the Take: role, sync and what it covers in Short time (dropped and
    unreadable ones reported, not used)."""
    import numpy as np

    import angles as angles_mod
    specs = {}
    try:
        for sp in json.loads(practice.SECTION.with_name("angles.json").read_text()):
            specs[sp.get("name")] = sp
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    dropped = set(info.get("dropped") or [])
    skip = set(info.get("skip") or [])  # left out by the owner (the SHORT preview's "render without", D77)
    refs, out = None, {}
    for name, fname in (info.get("angles") or {}).items():
        spec = {**specs.get(name, {}), "name": name}
        a = {"name": name, "role": angles_mod.role_of(spec), "used": False}
        out[name] = a
        path = d / fname if fname else None
        if name in dropped:
            a["reason"] = "dropped during the Take"
            continue
        if name in skip:
            a["reason"] = "left out (render without it)"
            continue
        if not path or not path.is_file():
            a["reason"] = "no file"
            continue
        orig = path
        try:
            path = _indexed(path, work)
            p = probe(path)
        except (RenderError, subprocess.SubprocessError) as e:
            a["reason"] = str(e)[-200:]
            continue
        if not p["video"]:
            a["reason"] = "no video"
            continue
        if refs is None:
            refs = {}
            for part in ("record", "rig", "di"):
                if tl["audio"][part]:
                    x = decode(tl["audio"][part], 0, None, 1, SYNC_SR)[:, 0]
                    refs[part] = x / (np.max(np.abs(x)) + 1e-9)
        sync = sync_angle(path, refs, tl["take_seconds"]) if refs else None
        if sync and sync["confidence"] >= SYNC_MIN_CONF:
            a.update(sync, method="audio")
        else:
            rig = Path(tl["audio"]["rig"])  # the recorders' clocks: both files end when the Take stops
            off = (orig.stat().st_mtime - p["duration"]) - (rig.stat().st_mtime - tl["take_seconds"])
            a.update(offset=round(off, 3), confidence=sync["confidence"] if sync else 0.0, method="clock",
                     ref=sync["ref"] if sync else None)
            warnings.append(f"the {name} Angle couldn't be synced by its audio"
                            f"{' (none)' if not sync else ''}: placed by its recorder's clock, maybe frames off")
        v = p["video"]
        a.update(path=str(path), spec=spec, video=v, used=True, video_start=round(v["start"], 4),
                 start=round(v["start"] + a["offset"] - tl["take_start"], 4),
                 end=round(v["end"] + a["offset"] - tl["take_start"], 4))
    return out


def _encode(d, tl, cuts, angles, master, work, progress, rig_live, poll):
    """One ffmpeg: each shot read from its Angle at the synced time, framed, at FPS; the mastered
    audio; paused while the rig is live."""
    args, chains = [], []
    for i, (a, b, name) in enumerate(cuts):
        ang = angles[name]
        ft = tl["take_start"] + a - ang["offset"]  # the Angle's file time
        frames = int(round((b - a) * FPS))
        # after -ss X a frame's pts is (file time - X); the shot wants (file time - ft): shift by X - ft
        # (> 0 only when the shot starts before the Angle's file); fps pads the start with the first frame
        args += ["-ss", f"{max(ft, 0):.4f}", "-t", f"{(b - a) + 0.5:.4f}", "-i", ang["path"]]
        chains.append(f"[{i}:v:0]setpts=PTS+{max(ft, 0) - ft:.4f}/TB,{picture(ang['spec'])},"
                      f"fps={FPS}:start_time=0,trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]")
    n = len(cuts)
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    out = work / "short.mp4"
    cmd = ["nice", "-n", "19", "ionice", "-c3", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
           "-progress", str(work / "progress.txt"), *args, "-i", str(master), "-filter_complex", graph,
           "-map", "[v]", "-map", f"{n}:a:0", "-r", str(FPS), *X264, *AAC, "-t", f"{tl['duration']:.4f}",
           "-movflags", "+faststart", str(out)]
    (work / "progress.txt").unlink(missing_ok=True)

    def tick(paused):
        try:
            done = re.findall(r"out_time_us=(\d+)", (work / "progress.txt").read_text())
            f = int(done[-1]) / 1e6 / tl["duration"] if done else 0.0
        except (OSError, ValueError):
            f = 0.0
        progress(0.3 + 0.65 * min(1.0, f), "paused: the rig is live" if paused else "encoding")
    with (work / "ffmpeg.log").open("w+b") as log:
        proc = studio.pausable(cmd, log, d, tick, rig_live=rig_live, poll=poll)
    if proc.returncode:
        tail = (work / "ffmpeg.log").read_bytes()[-600:].decode(errors="replace").strip()
        raise RenderError(f"the encode failed ({proc.returncode}): {tail.splitlines()[-1] if tail else ''}")
    return out


def _thumb(d, tl, cuts, angles, master, work):
    """A frame from the Wide or Fretboard Angle at the Short's loudest moment."""
    import numpy as np
    m = decode(master, 0, None, 1)[:, 0]
    hop = SR // 10
    n = len(m) // hop
    env = np.sqrt((m[: n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1)) if n else np.zeros(1)
    env = np.convolve(env, np.ones(4) / 4, mode="same")
    t = min((int(np.argmax(env)) + 0.5) * hop / SR, tl["duration"] - 1.0 / FPS)
    showing = next((c for c in cuts if c[0] <= t < c[1]), cuts[-1])[2]
    covers = [a for a in angles.values() if a.get("used") and a["start"] <= t <= a["end"]]
    order = lambda a: (0 if a["name"] == showing and a["role"] in ("wide", "fretboard") else  # noqa: E731
                       1 + ("wide", "fretboard", "picking").index(a["role"]) if a["role"] in ROLES else 4)
    ang = min(covers, key=order) if covers else angles[showing]
    ft = max(0.0, tl["take_start"] + t - ang["offset"])
    out = d / "thumb.jpg"
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{ft:.4f}", "-i", ang["path"],
                    "-frames:v", "1", "-vf", picture(ang['spec']), "-q:v", "3", str(work / "thumb.jpg")],
                   check=True, capture_output=True, timeout=120)
    (work / "thumb.jpg").replace(out)
    return {"time": round(t, 3), "angle": ang["name"]}


def _wait_rig(rig_live, poll, progress, at):
    while rig_live():
        progress(at, "paused: the rig is live")
        time.sleep(poll)


def render(take_dir, progress=lambda f, note="": None, rig_live=studio.rig_live, poll=5.0):
    """Make the Take's Short: <take>/short.mp4, short.json (this report) and thumb.jpg. Waits while
    the rig is live; the encode is paused (SIGSTOP) whenever it goes live. -> the report."""
    d = _take_dir(take_dir)
    info = _info(d)
    _wait_rig(rig_live, poll, progress, 0.0)
    progress(0.02, "mixing")
    wav, tl, audio_rep, warnings = _preview(d)
    warnings = list(warnings)
    tl["audio"] = audio_files(d, info.get("audio"))
    work = d / ".render"  # copies of the Angles and the encode in progress: gone however it ends
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        report = _render(d, info, Path(wav), tl, audio_rep, warnings, work, progress, rig_live, poll)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    report["qc"] = check_short(d, report, progress, rig_live, poll)
    progress(1.0, "")
    return report


def check_short(d, report, progress=lambda f, note="": None, rig_live=studio.rig_live, poll=5.0):
    """QC right after the render, in the same quiet job (qc.py, D77): <take>/qc.json. A QC that
    can't run says so in qc.json (not ok), never fails the render. -> {"ok", "problems"}."""
    import qc
    try:
        q = qc.check(d, progress=lambda f, note="": progress(0.97 + 0.03 * f, note or "checking the Short"),
                     rig_live=rig_live, poll=poll)
    except Exception as e:  # noqa: BLE001 - the Short is made; the verdict says it wasn't checked
        qc.failed(d, e, report.get("rendered", ""))
        q = qc.load(d) or {"ok": False, "problems": [str(e)]}
    return {"ok": bool(q.get("ok")), "problems": list(q.get("problems") or [])}


def _render(d, info, master, tl, audio_rep, warnings, work, progress, rig_live, poll):
    _wait_rig(rig_live, poll, progress, 0.15)
    progress(0.15, "syncing the Angles")
    angles = _angles(d, info, tl, warnings, work)
    usable = [a for a in angles.values() if a.get("used") and a["end"] > 0 and a["start"] < tl["duration"]]
    if not usable:
        raise RenderError("no Angle to show (all dropped, missing or outside the Section)")
    s = info["section"]
    grid, grid_source = bar_grid(s, tl["song_start"], tl["duration"])
    bounds = phrases(grid, 0.0, tl["duration"])
    bounds = [(round(a * FPS) / FPS, round(b * FPS) / FPS) for a, b in bounds]
    di_path = tl["audio"]["di"] or tl["audio"]["rig"]
    di = decode(di_path, tl["take_start"], tl["duration"], 1)[:, 0]
    feats = phrase_features(bounds, di)
    for i, p in enumerate(feats):
        p["role"] = role_for(p, i, len(feats))
    cuts = cut_list(feats, [{k: a[k] for k in ("name", "role", "start", "end")} for a in usable])
    cuts = [(round(a * FPS) / FPS, round(b * FPS) / FPS, n) for a, b, n in cuts]
    for a, b, name in cuts:
        ang = angles[name]
        if ang["start"] > a + 1.0 / FPS or ang["end"] < b - 1.0 / FPS:
            warnings.append(f"the {name} Angle doesn't cover {a:.2f}-{b:.2f} s: its edge frame is held")
    _wait_rig(rig_live, poll, progress, 0.3)
    progress(0.3, "encoding")
    made = _encode(d, tl, cuts, angles, master, work, progress, rig_live, poll)
    progress(0.96, "the thumbnail")
    thumb = _thumb(d, tl, cuts, angles, master, work)
    final_i, final_tp = loudness(path=made)
    if final_tp > CEILING_DBTP:
        warnings.append(f"the AAC's true peak is {final_tp:.2f} dBTP (over {CEILING_DBTP})")
    made.replace(d / "short.mp4")
    report = {
        "take": str(d), "short": str(d / "short.mp4"), "thumb": str(d / "thumb.jpg"), "report": str(d / "short.json"),
        "rendered": time.strftime("%Y-%m-%d %H:%M:%S"), "section": s.get("id") or d.parent.name, "name": s.get("name"),
        "duration": tl["duration"], "frames": tl["frames"], "size": list(SIZE), "fps": FPS,
        "timeline": {k: v for k, v in tl.items() if k != "audio"},
        "bar_grid": grid_source,
        "cuts": [{"start": round(a, 4), "end": round(b, 4), "angle": n, "role": angles[n]["role"]} for a, b, n in cuts],
        "phrases": feats,
        "angles": {n: {k: a.get(k) for k in ("role", "used", "reason", "offset", "video_start", "confidence", "method", "ref",
                                                        "start", "end")
                       if a.get(k) is not None} for n, a in angles.items()},
        "audio": audio_rep, "loudness": {"integrated_lufs": round(final_i, 2), "true_peak_dbtp": round(final_tp, 2),
                                          "mono_sum_drop_db": audio_rep["mono_sum_drop_db"],
                                          "low_end_share": audio_rep["low_end_share"], "measured_on": "short.mp4 (AAC)"},
        "thumbnail": thumb, "warnings": warnings,
        "todo": ["harmonics for phones (plan: low end phones can't play gets harmonics)", "car/subwoofer curve check"],
    }
    tmp = d / ".short.json.tmp"
    tmp.write_text(json.dumps(report, indent=1) + "\n")
    tmp.replace(d / "short.json")
    progress(0.97, "checking the Short")
    return report


# ---------------------------------------------------------------- shell
def main(argv):
    cmd = argv[1] if len(argv) > 1 else "takes"
    try:
        if cmd == "takes":
            for t in takes(argv[2] if len(argv) > 2 else None):
                j = t["job"]
                state = (f"render {j['state']} {round(100 * j.get('progress', 0))} % {j.get('note', '')}".strip()
                         if j and j["state"] != "done" else ("short.mp4" if t["short"] else "no Short"))
                mark = "*" if t["is_current_keeper"] else ("k" if t["keeper"] else " ")
                print(f"{mark} {t['section']:24s} take {t['take']} {t['recorded']} ({t['seconds']} s) · {state}\n    {t['dir']}")
        elif cmd == "render" and len(argv) == 3:
            j = queue_render(argv[2])
            print(f"Queued {j['id']}: {j['state']} (renders while the rig is closed)")
        elif cmd == "now" and len(argv) == 3:
            r = render(argv[2], progress=lambda f, note="": print(f"\r{round(100 * f):3d} % {note:30s}", end="", flush=True))
            print(f"\n{r['short']}\n" + json.dumps({k: r[k] for k in ("duration", "cuts", "loudness", "warnings", "qc")}, indent=1))
        elif cmd == "preview" and len(argv) == 3:
            print(mix_preview(argv[2]))
        elif cmd == "keep" and len(argv) == 3:
            print(keep(argv[2])["dir"])
        elif cmd == "delete" and len(argv) == 3:
            delete(argv[2])
        else:
            print(__doc__.split("\n\n")[-1])
            return 2
    except (RenderError, studio.StudioError, practice.SectionError) as e:
        print(f"render: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
