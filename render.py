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
first and last phrase and for sustained chords.

The cut (take.json "short": {"cut": ...}, D101): "hook" (the default) opens on the Take's best 1-2 s
(hook_windows/rate_hooks: the densest clean beats of the DI against the Record's guitar stem, fewest
misses), then plays the Section from its first bar with guitar, and ends on a downbeat; the sound
crossfades XFADE_S over each join and over the loop seam (the end fades into the hook's own lead-in),
so a Short that replays loops without a bump. "plain" is D58's: first note to end, no hook, no loop.
"tab" ("auto": on when the song is transcribed) burns NOTES' seven-string tab in as a scrolling strip
with a now-line, the song and artist and a thin progress bar, inside YouTube's safe area (SAFE).
"hook_rank" picks the next best hook (QC's TRY ANOTHER HOOK). The picture is encoded on the iGPU
(VAAPI H.264) when it works, x264 otherwise (ENCODER, D101).

Encoding waits for the rig to close, like Demucs: a render is a "render" job of studio.py's queue,
and its encode is paused (SIGSTOP) while Qtractor runs. Out: <take>/short.mp4, short.json (the
report) and thumb.jpg (the loudest moment, from the Wide or Fretboard Angle); then, in the same job,
qc.py checks the Short and writes qc.json (D77). take.json "skip": [Angle names] leaves Angles out.

  uv run render.py takes [SECTION]      the Takes (newest first), their Shorts and jobs
  uv run render.py render TAKE_DIR      queue the Take's Short (made while the rig is closed)
  uv run render.py now TAKE_DIR         render in the foreground (testing; still waits for the rig)
  uv run render.py preview TAKE_DIR     the Short's mastered audio only -> <take>/preview.wav
  uv run render.py cuts TAKE_DIR        three cuts for title / A-B tests -> <take>/cuts/{straight,hook,tab}.mp4
  uv run render.py keep|delete TAKE_DIR make the Take the Section's keeper / move it to the trash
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
import trash  # noqa: E402

NICE = ["nice", "-n", "19"]  # every ffmpeg here: the rig may be playing
SR = 48000  # the rig's rate: every part is decoded to it
SIZE = (1080, 1920)  # tests make it smaller
FPS = 60
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
VAAPI_DEVICE = "/dev/dri/renderD128"
VAAPI_MBPS = 24.0  # VBR target at 1080x1920 60 fps (scaled by area for other sizes); maxrate 1.5x (D101)
ENCODER = os.environ.get("SHORTS_ENCODER", "auto")  # "auto" (VAAPI if it works, else x264), "vaapi", "x264"
VIDEO_CODEC = os.environ.get("SHORTS_CODEC", "h264")  # or "hevc" (VAAPI only)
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
# the hook and the loop (D101)
DEFAULT_OPTIONS = {"cut": "hook", "tab": "auto", "hook_rank": 0}
HOOK_MIN_S, HOOK_AIM_S, HOOK_MAX_S = 1.0, 1.5, 2.0  # the cold open: whole beats, about this long
HOOK_SKIP_S = 2.0   # never from the Short's own first 2 s: the Section plays right after the hook
HOOK_TOL_S = 0.06   # a DI onset this close to one of the stem's (after the Take's median offset) is a hit
LOOP_MIN_S = 4.0    # the Section after the hook runs at least this long before the downbeat it loops on
XFADE_S = 0.05      # equal-power crossfade over each join and the loop seam
# YouTube's Shorts player covers the edges with its buttons and words: keep the tab inside (px at 1080x1920;
# the bottom and right are the larger of the organic measurements, the left and top Google's ad template)
SAFE = {"left": 48, "top": 288, "right": 192, "bottom": 480}
TAB_FONT = "Noto Sans Mono"
# D104: legible on a phone. D101 drew 44 px digits at 1080 wide (about 16 px on a 390 px phone screen, digits
# ~11 px tall) on all seven strings at a 78 %-opaque strip. Now: bigger digits, only the strings the
# notes use (never fewer than TAB_MIN_STRINGS), about TAB_BARS bars on screen, a near-opaque plate.
TAB_DIGIT_PX, TAB_GAP, TAB_MIN_STRINGS = 92, 98, 4
TAB_BARS = 1.25
TAB_PPS = (220, 760)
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
    """Move a Take to the trash (its Short with it; its queued render goes). If the trash can't be used,
    RenderError and it stays. If it was the keeper, `keeper` points at the newest
    other kept Take, or goes."""
    d = _take_dir(take_dir)
    if d.resolve().parent.parent != takes_dir().resolve():
        raise RenderError(f"not a Take under {takes_dir()}: {d}")
    link = d.parent / "keeper"
    was = link.is_symlink() and link.resolve() == d.resolve()
    try:
        trash.put(d)
    except trash.TrashError as e:
        raise RenderError(str(e)) from e
    (studio.queue_dir() / f"{job_id(d)}.json").unlink(missing_ok=True)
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


# ---------------------------------------------------------------- the hook and the loop (D101)
def options(info):
    """The Short's render options: take.json "short" over DEFAULT_OPTIONS."""
    o = {**DEFAULT_OPTIONS, **{k: v for k, v in (info.get("short") or {}).items() if v is not None}}
    if o["cut"] not in ("hook", "plain"):
        o["cut"] = DEFAULT_OPTIONS["cut"]
    return o


def _bar(downbeats):
    import numpy as np
    db_ = np.sort(np.asarray(downbeats, float))
    return float(np.median(np.diff(db_))) if len(db_) > 2 else 0.0


def hook_windows(downbeats, start, end):
    """Candidate cold opens in Short time: whole beats HOOK_MIN_S-HOOK_MAX_S long (nearest HOOK_AIM_S),
    starting on beat 1 or 3 of a bar; no grid: HOOK_AIM_S every 0.25 s. -> [(a, b)]."""
    import numpy as np
    bar = _bar(downbeats)
    if bar > 0:
        beat = bar / 4
        ks = [k for k in range(1, 33) if HOOK_MIN_S - 1e-6 <= k * beat <= HOOK_MAX_S + 1e-6]
        k = min(ks, key=lambda k: (abs(k * beat - HOOK_AIM_S), k)) if ks else max(1, int(round(HOOK_AIM_S / beat)))
        length = k * beat
        starts = sorted(float(d) + j * 2 * beat for d in downbeats for j in (0, 1))
    else:
        length = HOOK_AIM_S
        starts = np.arange(start, end, 0.25).tolist()  # plain numbers: short.json takes no numpy ones
    return [(round(a, 4), round(a + length, 4)) for a in starts if a >= start - 1e-6 and a + length <= end + 1e-6]


def rate_hooks(windows, di_onsets, expected=None, clips=(), levels=None, start=0.0, skip_s=HOOK_SKIP_S):
    """Rank cold opens by what the Take played there: DI onsets per second, times the square of the
    share of the Record's guitar notes (`expected`, Short time) the DI hit within HOOK_TOL_S, halved
    where the DI clipped. Windows in the Short's first skip_s go last. levels: callable (a, b) -> dB,
    the tie-break. -> [{"start", "end", "density", "expected", "hits", "missed", "share", "clipped", "score"}],
    best first; the ones that overlap a better one come after every one that doesn't."""
    import numpy as np
    on = np.sort(np.asarray(di_onsets, float))
    exp = None if expected is None else np.sort(np.asarray(expected, float))
    off = 0.0
    if exp is not None and len(exp) and len(on):
        near = [on[int(np.argmin(np.abs(on - e)))] - e for e in exp]
        near = [x for x in near if abs(x) <= 0.15]
        off = float(np.median(near)) if near else 0.0
    out = []
    for a, b in windows:
        n_on = int(np.count_nonzero((on >= a) & (on < b)))
        r = {"start": a, "end": b, "density": round(n_on / max(b - a, 1e-6), 2), "expected": None, "hits": None,
             "missed": None, "share": None, "clipped": any(a <= c < b for c in clips)}
        if exp is not None:
            e = exp[(exp + off >= a) & (exp + off < b)]
            hits = int(sum(bool(len(on)) and float(np.min(np.abs(on - (x + off)))) <= HOOK_TOL_S for x in e))
            share = hits / len(e) if len(e) else (0.5 if n_on else 0.0)
            r.update(expected=int(len(e)), hits=hits, missed=int(len(e) - hits), share=round(share, 3))
        else:
            share = 1.0
        r["score"] = round(r["density"] * share ** 2 * (0.5 if r["clipped"] else 1.0), 3)
        r["level_db"] = round(levels(a, b), 1) if levels else 0.0
        r["early"] = a < start + skip_s
        out.append(r)
    out.sort(key=lambda r: (r["early"], -r["score"], r["missed"] or 0, -r["level_db"], r["start"]))
    best, rest = [], []
    for r in out:
        (rest if any(r["start"] < x["end"] and x["start"] < r["end"] for x in best) else best).append(r)
    return best + rest


def hook_plan(hook, downbeats, duration, first_guitar=0.0, longest=LONGEST_S, fps=FPS):
    """The hook cut's timeline: the hook, then the Section from the last downbeat at or before its
    first guitar note (a count-in bar is skipped), to the latest downbeat that keeps the whole under
    `longest` (the Section's own end when it sits on one). Times on frames.
    -> {"segments": [{"out", "src", "len"}], "start", "end", "duration"}."""
    import numpy as np
    fr = lambda t: round(round(float(t) * fps) / fps, 6)  # noqa: E731
    h0, h1 = fr(hook["start"]), fr(hook["end"])
    hl = fr(h1 - h0)
    db_ = np.sort(np.asarray(downbeats, float))
    tol = 1.0 / fps
    a0 = 0.0
    before = db_[(db_ <= first_guitar + 0.05) & (db_ > tol)] if len(db_) else []  # the bar the guitar comes in on
    if first_guitar > 0.3 and len(before):
        a0 = fr(before[-1])
    if len(db_) > 2 and first_guitar > 0.3:  # a pickup late in its bar: from its beat, not two beats of nothing
        beat = _bar(db_) / 4
        if beat > 0 and first_guitar - a0 > 2 * beat + 0.05:
            a0 = fr(a0 + np.floor((first_guitar + 0.05 - a0) / beat) * beat)
    end = fr(duration)
    if len(db_) > 2:
        cands = [fr(t) for t in db_ if a0 + LOOP_MIN_S <= t <= duration + tol and hl + t - a0 <= longest + 1e-6]
        if cands:
            end = min(cands[-1], fr(duration))
    if hl + end - a0 > longest:
        end = fr(a0 + longest - hl)
    segs = [{"out": 0.0, "src": h0, "len": hl}, {"out": hl, "src": a0, "len": fr(end - a0)}]
    return {"segments": segs, "start": a0, "end": end, "duration": fr(hl + end - a0)}


def src_of(segments, u):
    """Short (output) time -> Section time through the cut's segments."""
    for s in segments:
        if s["out"] - 1e-9 <= u < s["out"] + s["len"] - 1e-9:
            return s["src"] + u - s["out"]
    s = segments[-1]
    return s["src"] + u - s["out"]


def splice(mix, segments, pad, rate=SR, xfade=XFADE_S, loop=True):
    """The cut's sound from the Section's mix (Section time -pad at sample 0): each segment in turn,
    an equal-power crossfade of `xfade` centred on each join, and (loop) the same over the seam where
    the Short starts again: its last xfade/2 fades into the hook's lead-in, its first xfade/2 out of
    the Section's continuation. -> float32 (n, ch)."""
    import numpy as np
    x = np.asarray(mix, np.float32)
    n = int(round(sum(s["len"] for s in segments) * rate))
    out = np.zeros((n, x.shape[1]), np.float32)
    def at(src, k):  # k samples of the mix from Section time src, silence outside it
        i = int(round((src + pad) * rate))
        y = np.zeros((k, x.shape[1]), np.float32)
        a, b = max(0, i), min(len(x), i + k)
        if b > a:
            y[a - i: b - i] = x[a:b]
        return y
    for s in segments:
        i0 = int(round(s["out"] * rate))
        k = min(int(round(s["len"] * rate)), n - i0)
        out[i0: i0 + k] = at(s["src"], k)
    h = int(round(xfade * rate / 2))
    if h <= 0:
        return out
    ramp = (np.arange(2 * h) + 0.5) / (2 * h)
    fin, fout = np.sin(ramp * np.pi / 2)[:, None], np.cos(ramp * np.pi / 2)[:, None]
    joins = [(segments[i], segments[i + 1]) for i in range(len(segments) - 1)]
    for a, b in joins:
        j = int(round(b["out"] * rate))
        lo, hi = max(0, j - h), min(n, j + h)
        if hi - lo < 2 * h:
            continue
        out[lo:hi] = at(a["src"] + a["len"] - h / rate, 2 * h) * fout + at(b["src"] - h / rate, 2 * h) * fin
    if loop and n > 4 * h:
        last, first = segments[-1], segments[0]
        tail = at(last["src"] + last["len"] - h / rate, 2 * h) * fout + at(first["src"] - h / rate, 2 * h) * fin
        out[n - h:] = tail[:h]
        out[:h] = tail[h:]
    return out


def seam_level_db(x, rate=SR, window_s=0.25):
    """The loop seam's level jump: RMS dB of the last window_s against the first. -> dB (end - start)."""
    import numpy as np
    k = int(window_s * rate)
    rms = lambda y: 20 * np.log10(np.sqrt(np.mean(np.asarray(y, np.float64) ** 2)) + 1e-9)  # noqa: E731
    return round(float(rms(x[-k:]) - rms(x[:k])), 2)


def out_downbeats(segments, downbeats):
    """The Section's downbeats where the cut plays them (Short time), joins left out."""
    out = []
    for sg in segments:
        for g in downbeats:
            if sg["src"] + 1e-3 < g < sg["src"] + sg["len"] - 1e-3:
                out.append(round(sg["out"] + g - sg["src"], 4))
    return sorted(out)


def loop_jump(x, downbeats_out, window_s, rate=SR):
    """How much the level jumps where the Short starts again, against how much it jumps at its own
    downbeats (music gets louder on a downbeat; a loop shouldn't more than that). Windows of
    window_s (a beat) either side. -> {"seam_db": start - end, "downbeats_db": their median, "excess_db"}."""
    import numpy as np
    y = np.asarray(x, np.float64)
    y = y.mean(axis=1) if y.ndim > 1 else y
    k = max(1, int(window_s * rate))
    lvl = lambda z: 20 * np.log10(np.sqrt(np.mean(z ** 2)) + 1e-9)  # noqa: E731
    seam = float(lvl(y[:k]) - lvl(y[-k:]))
    nat = [float(lvl(y[i: i + k]) - lvl(y[i - k: i])) for i in (int(round(t * rate)) for t in downbeats_out) if k <= i <= len(y) - k]
    med = float(np.median(nat)) if nat else 0.0
    return {"seam_db": round(seam, 2), "downbeats_db": round(med, 2), "excess_db": round(seam - med, 2), "downbeats": len(nat)}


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


def _master(mix, work, rate=SR, name="master.wav"):
    """Gain to TARGET_LUFS, then a limiter at 4x the rate to LIMIT_DBFS; one correction pass for what
    the limiter took. -> (path of the mastered WAV, its LUFS, its true peak, the gain used)."""
    src = write_wav(work / f"mix-{name}", mix, rate)
    lufs, _ = loudness(mix, rate=rate)
    if lufs == float("-inf"):
        raise RenderError("the mix is silent")
    gain, out = TARGET_LUFS - lufs, work / name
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


def _decode_padded(path, start, duration, channels, pad):
    """decode() from start - pad for duration + 2 pad, silence where that runs before the file."""
    import numpy as np
    a = start - pad
    x = decode(path, max(0.0, a), duration + 2 * pad - max(0.0, -a), channels)
    if a < 0:
        x = np.vstack([np.zeros((int(round(-a * SR)), channels), np.float32), x])
    return x[: int(round((duration + 2 * pad) * SR))]


def _mix_raw(info, tl, warnings, pad=0.0):
    """Backing + Rig Print + Dry Blend over the Short, levelled (not mastered); `pad` s more on each
    side (for the hook cut's crossfades), levels measured without it. -> (mix (n, 2), report)."""
    import numpy as np
    s = info["section"]
    backing = _backing_of(s)
    stem = studio.stems_dir(tl["song_id"]) / "guitar.flac"
    t0, dur, song0 = tl["take_start"], tl["duration"], tl["song_start"]
    k0, n = int(round(pad * SR)), int(round(dur * SR))
    body = lambda x: x[k0: k0 + n]  # noqa: E731
    rig = _decode_padded(tl["audio"]["rig"], t0, dur, 2, pad)
    di = _decode_padded(tl["audio"]["di"], t0, dur, 1, pad)[:, 0] if tl["audio"]["di"] else None
    # a Backing runs studio.stem_lag late against the Record the Take played along to (D60)
    bk = _decode_padded(backing, song0 + studio.stem_lag(tl["song_id"]), dur, 2, pad)
    l_bk, _ = loudness(body(bk))
    l_rig, _ = loudness(body(rig))
    if l_rig == float("-inf"):
        raise RenderError("the Rig Print is silent over the Section")
    rep = {"backing": str(backing), "backing_lufs": round(l_bk, 2), "rig_print_lufs": round(l_rig, 2)}
    bus = rig.copy()
    if di is not None:
        l_di, _ = loudness(body(di))
        if l_di > float("-inf"):
            g_dry = l_rig + DRY_BLEND_DB - l_di
            bus += (di * db(g_dry))[:, None]
            rep.update(di_lufs=round(l_di, 2), dry_blend_gain_db=round(g_dry, 2), dry_blend_db=DRY_BLEND_DB)
    else:
        warnings.append("no DI: no Dry Blend")
    l_bus, _ = loudness(body(bus))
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
    rep.update(record_guitar_vs_backing_db=round(ratio, 2), ratio_source=source, over_record_db=OVER_RECORD_DB,
               guitar_vs_backing_db=round(ratio + OVER_RECORD_DB, 2), rig_gain_db=round(g_rig, 2))
    return bk + bus * db(g_rig), rep


def _master_report(mix, work, name="master.wav"):
    """_master, and the numbers short.json keeps about it. -> (path, report)."""
    import numpy as np
    master, i, tp, gain = _master(mix, work, name=name)
    m = decode(master, 0, None, 2)
    mono = m.mean(axis=1, keepdims=True)
    i_mono, _ = loudness(np.hstack([mono, mono]))
    spec = np.abs(np.fft.rfft(mono[:, 0].astype(np.float64))) ** 2
    freqs = np.fft.rfftfreq(len(mono), 1 / SR)
    return master, {"master_gain_db": round(gain, 2), "integrated_lufs": round(i, 2), "true_peak_dbtp": round(tp, 2),
                    "mono_sum_drop_db": round(i - i_mono, 2),
                    "low_end_share": round(float(spec[freqs < 100].sum() / max(spec.sum(), 1e-12)), 4),
                    "harmonics_for_phones": "TODO: not done (plan: harmonics for low end phones can't play)"}


def _mix(info, tl, warnings, work):
    """Backing + Rig Print + Dry Blend over the Short, levelled and mastered. -> (master path, report)."""
    mix, rep = _mix_raw(info, tl, warnings)
    master, m = _master_report(mix, work)
    return master, {**rep, **m}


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


# ---------------------------------------------------------------- the encoder (D101)
_VAAPI = {}


def vaapi_ok(codec=None):
    """Whether this machine encodes on the iGPU (VAAPI): a 0.1 s test encode, once per process."""
    codec = codec or VIDEO_CODEC
    if codec not in _VAAPI:
        ok = Path(VAAPI_DEVICE).exists() and shutil.which("ffmpeg") is not None
        if ok:
            try:
                r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-vaapi_device", VAAPI_DEVICE, "-f", "lavfi", "-i",
                                    "testsrc2=s=128x128:r=30:d=0.1", "-vf", "format=nv12,hwupload", "-c:v", f"{codec}_vaapi",
                                    "-f", "null", "-"], capture_output=True, timeout=30)
                ok = r.returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
        _VAAPI[codec] = ok
    return _VAAPI[codec]


def encoder(kind=None):
    """"vaapi" or "x264": ENCODER, with "auto" = VAAPI where it works."""
    kind = kind or ENCODER
    if kind == "auto":
        return "vaapi" if vaapi_ok() else "x264"
    return kind


def video_args(kind, size=None):
    """-> (args before the inputs, filters after the picture, codec args) for an encoder."""
    if kind != "vaapi":
        return [], "", list(X264)
    w, h = size or SIZE
    mbps = max(1.0, VAAPI_MBPS * w * h / (1080 * 1920))
    return (["-vaapi_device", VAAPI_DEVICE], ",format=nv12,hwupload",
            ["-c:v", f"{VIDEO_CODEC}_vaapi", "-rc_mode", "VBR", "-b:v", f"{mbps:.2f}M", "-maxrate", f"{1.5 * mbps:.2f}M",
             "-g", str(2 * FPS)])


# ---------------------------------------------------------------- the tab overlay (D101)
def _ass_color(rgb, alpha=0):
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def _ass_time(t):
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _ass_text(text):
    return str(text).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def tab_strings(notes):
    """The strings the tab draws (D104): the span the notes use, at least TAB_MIN_STRINGS (widened toward
    the low strings), so a riff on four strings gets four lines and bigger digits instead of seven."""
    used = sorted({int(n.get("string") or 0) for n in notes if 1 <= int(n.get("string") or 0) <= 7})
    if not used:
        return list(range(1, 8))
    lo, hi = used[0], used[-1]
    while hi - lo + 1 < TAB_MIN_STRINGS:
        if hi < 7:
            hi += 1
        elif lo > 1:
            lo -= 1
        else:
            break
    return list(range(lo, hi + 1))


def tab_layout(size=None, strings=None):
    """Where the tab strip sits in the frame: inside SAFE (scaled to `size`), its bottom on the safe
    area's bottom, one line per string in `strings` (default all seven; tab_strings picks the span the
    notes use). -> {"x0", "x1", "y0", "y1", "rows" (y of each shown string, in order), "strings",
    "x_left", "x_right", "x_now", "font", "gap", "bar_y", "bar_h", "caption_y", "k"}."""
    w, h = size or SIZE
    k = w / 1080
    strings = list(strings or range(1, 8))
    gap, font, pad, bar_h = TAB_GAP * k, TAB_DIGIT_PX * k, 40 * k, 12 * k
    x0, x1 = SAFE["left"] * k, w - SAFE["right"] * k
    y1 = h - SAFE["bottom"] * k
    y0 = y1 - ((len(strings) - 1) * gap + 2 * pad + bar_h + 14 * k)
    rows = [y0 + pad + i * gap for i in range(len(strings))]
    x_left = x0 + 84 * k
    x_right = x1 - 20 * k
    return {"k": k, "x0": x0, "x1": x1, "y0": y0, "y1": y1, "rows": rows, "strings": strings, "x_left": x_left,
            "x_right": x_right, "x_now": x_left + 0.22 * (x_right - x_left), "font": font, "gap": gap, "bar_h": bar_h,
            "bar_y": y1 - bar_h - 10 * k, "caption_y": y0 - 14 * k}


def tab_speed(notes, lay, bar_s=None):
    """Pixels per second: fast enough that two notes on one string never touch (the 10th percentile of
    the gaps between a string's notes gets 1.4 fret widths) and that the strip shows about TAB_BARS bars
    (bar_s: a bar's length; D104: fewer notes at a time, bigger), within TAB_PPS px/s at 1080 wide."""
    import numpy as np
    gaps = []
    for st in range(1, 8):
        ts = sorted(float(n["t"]) for n in notes if n.get("string") == st)
        gaps += [b - a for a, b in zip(ts, ts[1:]) if b - a > 0.01]
    k = lay["k"]
    lo, hi = TAB_PPS[0] * k, TAB_PPS[1] * k
    need = 1.4 * 1.2 * lay["font"] / max(float(np.percentile(gaps, 10)), 1e-3) if gaps else 0.0
    if bar_s and bar_s > 0:
        need = max(need, (lay["x_right"] - lay["x_left"]) / (TAB_BARS * bar_s))
    if not need:
        return 300 * k
    return float(min(hi, max(lo, need)))


def tab_ass(notes, segments, duration, caption, sub="", size=None, loop=False, bar_s=None):
    """The tab strip as an ASS script (libass burns it in): a dark strip with the seven strings
    (e B G D A E B), each note's fret scrolling right to left through a now-line (gold as it's
    played, then grey), the song and artist over it and a progress bar under it. notes: [{"t" (Section
    time), "string" 1-7, "fret", "tech"}]; segments: the cut's (out, src, len): a note is drawn where
    the Short plays it (once per segment that holds it), so the next segment's notes scroll in
    before its cut; loop: the hook's notes scroll in before the end too, and the last notes trail
    out at the start. bar_s: a bar's length, so the strip shows about TAB_BARS bars (D104). Only the
    strings the notes use are drawn (tab_strings). -> (script text, {"events", "px_per_s", "strings",
    "layout"})."""
    w, h = size or SIZE
    lay = tab_layout(size, tab_strings(notes))
    k = lay["k"]
    pps = tab_speed(notes, lay, bar_s)
    ahead, behind = (lay["x_right"] - lay["x_now"]) / pps, (lay["x_now"] - lay["x_left"]) / pps
    white, gold, grey, red = (245, 245, 245), (255, 200, 40), (150, 150, 150), (255, 77, 77)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Draw,{TAB_FONT},20,{_ass_color(white)},{_ass_color(white)},{_ass_color((0, 0, 0))},{_ass_color((0, 0, 0), 255)},0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Fret,{TAB_FONT},{lay['font']:.1f},{_ass_color(white)},{_ass_color(white)},{_ass_color((6, 6, 10), 0x00)},{_ass_color((0, 0, 0), 255)},-1,0,0,0,100,100,0,0,3,{2 * k:.1f},0,5,0,0,0,1
Style: Name,{TAB_FONT},{0.62 * lay['font']:.1f},{_ass_color((205, 205, 205))},{_ass_color(white)},{_ass_color((0, 0, 0))},{_ass_color((0, 0, 0), 255)},-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: Caption,{TAB_FONT},{64 * k:.1f},{_ass_color(white)},{_ass_color(white)},{_ass_color((0, 0, 0))},{_ass_color((0, 0, 0), 0x40)},-1,0,0,0,100,100,0,0,1,{4 * k:.1f},{1.5 * k:.1f},1,0,0,0,1
Style: Sub,{TAB_FONT},{48 * k:.1f},{_ass_color((255, 210, 90))},{_ass_color(white)},{_ass_color((0, 0, 0))},{_ass_color((0, 0, 0), 0x40)},-1,0,0,0,100,100,0,0,1,{3 * k:.1f},0,1,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    end = _ass_time(duration + 0.05)
    ev = []

    def rect(x, y, rw, rh, color, alpha=0, layer=0, extra=""):
        ev.append(f"Dialogue: {layer},{_ass_time(0)},{end},Draw,,0,0,0,,{{\\an7\\pos({x:.1f},{y:.1f})\\1c{_ass_color(color)[4:]}"
                  f"\\1a&H{alpha:02X}&{extra}\\p1}}m 0 0 l {rw:.1f} 0 {rw:.1f} {rh:.1f} 0 {rh:.1f}{{\\p0}}")
    x0, x1, y0, y1 = lay["x0"], lay["x1"], lay["y0"], lay["y1"]
    rect(x0, y0, x1 - x0, y1 - y0, (8, 8, 12), 0x12)  # near-opaque: the digits read over any picture (D104)
    row = {st: y for st, y in zip(lay["strings"], lay["rows"])}
    for st, y in row.items():
        rect(lay["x_left"] - 8 * k, y - 1.5 * k, lay["x_right"] - lay["x_left"] + 16 * k, 3 * k, (225, 225, 225), 0x50, 1)
        ev.append(f"Dialogue: 2,{_ass_time(0)},{end},Name,,0,0,0,,{{\\an5\\pos({x0 + 38 * k:.1f},{y:.1f})}}{'eBGDAEB'[st - 1]}")
    # the now-line under the frets (D104): the note being played reads whole, on its own box
    rect(lay["x_now"] - 3 * k, y0 + 10 * k, 6 * k, lay["rows"][-1] - y0 + 14 * k, red, 0x10, 2)
    bx0, bx1, by, bh = x0 + 10 * k, x1 - 10 * k, lay["bar_y"], lay["bar_h"]
    rect(bx0, by, bx1 - bx0, bh, (255, 255, 255), 0xB0, 1)
    rect(bx0, by, bx1 - bx0, bh, red, 0, 2,
         f"\\clip({bx0:.0f},{by:.0f},{bx0 + 1:.0f},{by + bh:.0f})\\t(0,{int(duration * 1000)},\\clip({bx0:.0f},{by:.0f},{bx1:.0f},{by + bh:.0f}))")
    if caption:
        ev.append(f"Dialogue: 3,{_ass_time(0)},{end},Caption,,0,0,0,,{{\\an1\\pos({x0 + 4 * k:.1f},{lay['caption_y']:.1f})}}"
                  f"{_ass_text(caption)}" + (f"{{\\rSub}}  {_ass_text(sub)}" if sub else ""))
    played = []  # (Short time, note) for every note the cut plays
    for sg in segments:
        u0, s0, L = float(sg["out"]), float(sg["src"]), float(sg["len"])
        for n in notes:
            if 1 <= int(n.get("string") or 0) <= 7 and int(n.get("fret", -1)) >= 0 and s0 - 1e-6 <= float(n["t"]) < s0 + L - 1e-6:
                played.append((u0 + float(n["t"]) - s0, n))
    if loop:
        played += [(u + duration, n) for u, n in played if u < ahead] + [(u - duration, n) for u, n in played if u > duration - behind]
    n_ev = 0
    for un, n in sorted(played, key=lambda x: x[0]):
        st, fret = int(n["string"]), int(n["fret"])
        a, b = round(max(0.0, un - ahead), 2), round(min(duration, un + behind), 2)
        if b - a < 0.02:
            continue
        x = lambda u: lay["x_now"] + (un - u) * pps  # noqa: E731
        y = row[st]
        cross = int(round((un - a) * 1000))
        tags = f"\\an5\\move({x(a):.1f},{y:.1f},{x(b):.1f},{y:.1f})"
        if 0 <= cross <= (b - a) * 1000:
            tags += (f"\\t({cross},{cross + 60},\\1c{_ass_color(gold)[4:]}\\fscx118\\fscy118)"
                     f"\\t({cross + 220},{cross + 380},\\1c{_ass_color(grey)[4:]}\\fscx100\\fscy100)")
        elif cross < 0:
            tags += f"\\1c{_ass_color(grey)[4:]}"
        ev.append(f"Dialogue: 3,{_ass_time(a)},{_ass_time(b)},Fret,,0,0,0,,{{{tags}}}{fret}{_ass_text(n.get('tech') or '')}")
        n_ev += 1
    return head + "\n".join(ev) + "\n", {"events": n_ev, "px_per_s": round(pps, 1), "strings": lay["strings"],
                                          "layout": {k_: round(v, 1) for k_, v in lay.items() if k_ not in ("rows", "strings")}}


def tab_for(info, tl, grid, opts, warnings):
    """The tab the overlay draws: NOTES' notes for the Section (the owner's corrections over the
    transcription) in Section time, the share of its bars checked by ear, and the caption. None when
    the tab is off, or "auto" and the song isn't transcribed."""
    want = opts.get("tab", "auto")
    if want in (False, "off", 0, None):
        return None
    import notes as notes_mod
    s = info["section"]
    try:
        song_id = notes_mod.song_of(s)
        sn = notes_mod.section_notes(s, song_id=song_id)
        c = notes_mod.load_corrections(song_id)
    except Exception as e:  # noqa: BLE001 - no tab is never a failed render
        sn, c = None, {}
        if want is True or want == "on":
            warnings.append(f"no tab: {e}")
    if not sn or not sn["notes"]:
        if want is True or want == "on":
            warnings.append("no tab: the song isn't transcribed (NOTES)")
        return None
    s0 = tl["song_start"]
    notes = [{"t": round(float(n["t"]) - s0, 4), "string": n["string"], "fret": n["fret"], "tech": n.get("tech") or ""}
             for n in sn["notes"] if n.get("string") and n.get("fret", -1) >= 0]
    bars = [g for g in grid if -0.05 <= g < tl["duration"] - 0.5]
    first, end = float(s.get("first_note", s["cue"])), float(s["end"])
    verified = [v for v in (c.get("verified") or []) if first - 0.05 <= float(v) < end]
    caption, sub = s.get("name") or "", ""
    try:
        import youtube
        m = youtube.metadata(s, youtube.record_tags(s.get("record", "")))
        caption, sub = f"{m['song']} · {m['artist']}", (m.get("part") or "")
    except Exception:  # noqa: BLE001 - untagged Records still get a tab, captioned with the Section's name
        pass
    diffs = sorted(b - a for a, b in zip(bars, bars[1:]) if b - a > 0.2)
    return {"notes": notes, "caption": caption, "sub": sub, "bars": max(1, len(bars)),
            "verified": min(len(verified), max(1, len(bars))), "song_id": song_id,
            "bar_s": round(diffs[len(diffs) // 2], 3) if diffs else None}


# ---------------------------------------------------------------- the encode
def _encode(d, tl, shots, angles, master, work, progress, rig_live, poll, duration=None, overlay=None,
            out_name="short.mp4", kind=None):
    """One ffmpeg: each shot (out start, out end, Angle, Section time of its start) read from its Angle
    at the synced time, framed, at FPS; the tab burnt in (overlay: an ASS file); the mastered audio;
    paused while the rig is live. VAAPI falls back to x264 if the GPU encode fails.
    -> (path, the encoder that made it)."""
    duration = tl["duration"] if duration is None else duration
    kind = encoder(kind)
    args, chains = [], []
    for i, (a, b, name, src) in enumerate(shots):
        ang = angles[name]
        ft = tl["take_start"] + src - ang["offset"]  # the Angle's file time
        frames = int(round((b - a) * FPS))
        # after -ss X a frame's pts is (file time - X); the shot wants (file time - ft): shift by X - ft
        # (> 0 only when the shot starts before the Angle's file); fps pads the start with the first frame
        args += ["-ss", f"{max(ft, 0):.4f}", "-t", f"{(b - a) + 0.5:.4f}", "-i", ang["path"]]
        chains.append(f"[{i}:v:0]setpts=PTS+{max(ft, 0) - ft:.4f}/TB,{picture(ang['spec'])},"
                      f"fps={FPS}:start_time=0,trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]")
    n = len(shots)
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0"
    if overlay:
        rel = os.path.relpath(overlay, d).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        graph += f",ass=filename={rel}"
    out = work / out_name

    def run(kind):
        pre, tail, codec = video_args(kind)
        cmd = ["nice", "-n", "19", "ionice", "-c3", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
               "-progress", str(work / "progress.txt"), *pre, *args, "-i", str(master), "-filter_complex", graph + tail + "[v]",
               "-map", "[v]", "-map", f"{n}:a:0", "-r", str(FPS), *codec, *AAC, "-t", f"{duration:.4f}",
               "-movflags", "+faststart", str(out)]
        (work / "progress.txt").unlink(missing_ok=True)

        def tick(paused):
            try:
                done = re.findall(r"out_time_us=(\d+)", (work / "progress.txt").read_text())
                f = int(done[-1]) / 1e6 / duration if done else 0.0
            except (OSError, ValueError):
                f = 0.0
            progress(0.3 + 0.65 * min(1.0, f), "paused: the rig is live" if paused else "encoding")
        with (work / "ffmpeg.log").open("w+b") as log:
            return studio.pausable(cmd, log, d, tick, rig_live=rig_live, poll=poll)
    proc = run(kind)
    if proc.returncode and kind == "vaapi":
        kind = "x264"
        proc = run(kind)
    if proc.returncode:
        tail = (work / "ffmpeg.log").read_bytes()[-600:].decode(errors="replace").strip()
        raise RenderError(f"the encode failed ({proc.returncode}): {tail.splitlines()[-1] if tail else ''}")
    return out, kind


def _thumb(d, tl, shots, angles, master, work, at=None, out=None, segments=None):
    """A frame from the Wide or Fretboard Angle at `at` (Short time; the hook's middle), else the
    Short's loudest moment."""
    import numpy as np
    duration = shots[-1][1]
    if at is None:
        m = decode(master, 0, None, 1)[:, 0]
        hop = SR // 10
        n = len(m) // hop
        env = np.sqrt((m[: n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1)) if n else np.zeros(1)
        env = np.convolve(env, np.ones(4) / 4, mode="same")
        at = (int(np.argmax(env)) + 0.5) * hop / SR
    t = min(at, duration - 1.0 / FPS)
    shot = next((c for c in shots if c[0] <= t < c[1]), shots[-1])
    src = shot[3] + t - shot[0]
    showing = shot[2]
    covers = [a for a in angles.values() if a.get("used") and a["start"] <= src <= a["end"]]
    order = lambda a: (0 if a["name"] == showing and a["role"] in ("wide", "fretboard") else  # noqa: E731
                       1 + ("wide", "fretboard", "picking").index(a["role"]) if a["role"] in ROLES else 4)
    ang = min(covers, key=order) if covers else angles[showing]
    ft = max(0.0, tl["take_start"] + src - ang["offset"])
    out = out or d / "thumb.jpg"
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{ft:.4f}", "-i", ang["path"],
                    "-frames:v", "1", "-vf", picture(ang['spec']), "-q:v", "3", str(work / "thumb.jpg")],
                   check=True, capture_output=True, timeout=120)
    (work / "thumb.jpg").replace(out)
    return {"time": round(t, 3), "angle": ang["name"]}


def _wait_rig(rig_live, poll, progress, at):
    while rig_live():
        progress(at, "paused: the rig is live")
        studio.nap(poll)  # GuitarMood's "done for today" wakes it at once (D104)


def render(take_dir, progress=lambda f, note="": None, rig_live=studio.rig_live, poll=5.0, cuts=False):
    """Make the Take's Short: <take>/short.mp4, short.json (this report) and thumb.jpg (and, with
    cuts, the three test cuts under <take>/cuts/). Waits while the rig is live; the encode is paused
    (SIGSTOP) whenever it goes live. -> the report."""
    d = _take_dir(take_dir)
    info = _info(d)
    cuts = cuts or bool((info.get("short") or {}).get("cuts"))
    _wait_rig(rig_live, poll, progress, 0.0)
    progress(0.02, "mixing")
    wav, tl, audio_rep, warnings = _preview(d)
    warnings = list(warnings)
    tl["audio"] = audio_files(d, info.get("audio"))
    work = d / ".render"  # copies of the Angles and the encode in progress: gone however it ends
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        report = _render(d, info, Path(wav), tl, audio_rep, warnings, work, progress, rig_live, poll, cuts)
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


def _clip_times(x, rate=SR, level=0.998, run=3):
    import numpy as np
    hot = np.abs(np.asarray(x)) >= level
    if not hot.any():
        return []
    dd = np.diff(np.concatenate([[0], hot.astype(np.int8), [0]]))
    a, b = np.flatnonzero(dd == 1), np.flatnonzero(dd == -1)
    return [i / rate for i, j in zip(a, b) if j - i >= run]


def _plain(grid, dur, di, usable, angles, warnings):
    bounds = phrases(grid, 0.0, dur)
    bounds = [(round(a * FPS) / FPS, round(b * FPS) / FPS) for a, b in bounds]
    feats = phrase_features(bounds, di)
    for i, p in enumerate(feats):
        p["role"] = role_for(p, i, len(feats))
    cuts = cut_list(feats, [{k: a[k] for k in ("name", "role", "start", "end")} for a in usable])
    shots = [(round(a * FPS) / FPS, round(b * FPS) / FPS, n, round(a * FPS) / FPS) for a, b, n in cuts]
    return {"kind": "plain", "segments": [{"out": 0.0, "src": 0.0, "len": dur}], "shots": shots, "phrases": feats,
            "duration": dur, "start": 0.0, "end": dur}


def first_sound(di, di_on, rate=SR, rel_db=-20.0, block_s=0.01):
    """When the guitar first plays: its first onset, or sooner where the DI is already within rel_db of its
    loud level (an onset detector can't see a note struck at the very first sample). -> s."""
    import numpy as np
    first = float(di_on[0]) if len(di_on) else 0.0
    x = np.asarray(di, np.float64)
    hop = max(1, int(rate * block_s))
    n = len(x) // hop
    if n:
        rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
        hit = np.flatnonzero(rms >= max(float(np.percentile(rms, 95)), 1e-7) * 10 ** (rel_db / 20))
        if len(hit):
            first = min(first, float(hit[0]) * block_s)
    return first


def _hook_cut(hook, grid, dur, di, di_on, usable, angles):
    """The hook cut: the hook on the closest Angle there is (it opens on the hands), then the
    Section's own edit from plan["start"] to plan["end"], shifted to follow it."""
    plan = hook_plan(hook, grid, dur, first_sound(di, di_on))
    h, sec = plan["segments"]
    cover = [a for a in usable if a["start"] <= h["src"] + 1.0 / FPS and a["end"] >= h["src"] + h["len"] - 1.0 / FPS] or usable
    rank = {"fretboard": 0, "picking": 1, "wide": 2}
    first = min(cover, key=lambda a: (rank.get(a["role"], 3), a["name"]))
    bounds = phrases(grid, sec["src"], sec["src"] + sec["len"])
    bounds = [(round(a * FPS) / FPS, round(b * FPS) / FPS) for a, b in bounds]
    feats = phrase_features(bounds, di)
    for i, p in enumerate(feats):
        p["role"] = role_for(p, i, len(feats))
    cuts = cut_list(feats, [{k: a[k] for k in ("name", "role", "start", "end")} for a in usable])
    shift = h["len"] - sec["src"]
    fr = lambda t: round(t * FPS) / FPS  # noqa: E731
    shots = [(0.0, fr(h["len"]), first["name"], fr(h["src"]))]
    shots += [(fr(a + shift), fr(b + shift), n, fr(a)) for a, b, n in cuts]
    return {"kind": "hook", "segments": plan["segments"], "shots": shots, "phrases": feats, "duration": plan["duration"],
            "start": plan["start"], "end": plan["end"], "hook": hook, "grid": [float(g) for g in grid]}


def _master_for(cut, info, tl, work, cache):
    """The cut's mastered sound: the plain cut's is preview.wav; the hook cut's is spliced from the
    Section's mix (crossfaded joins and loop seam) and mastered again. -> (path, its numbers)."""
    if cut["kind"] == "plain":
        return cache["plain"], {}
    key = json.dumps(cut["segments"])
    if key not in cache:
        if "raw" not in cache:
            cache["raw"] = _mix_raw(info, tl, [], pad=XFADE_S)[0]
        y = splice(cache["raw"], cut["segments"], XFADE_S)
        path, rep = _master_report(y, work, f"hook-{len(cache)}.wav")
        m = decode(path, 0, None, 2)
        bar = _bar(cut["grid"]) if len(cut.get("grid", [])) > 2 else 0.0
        rep["seam_level_db"] = seam_level_db(m)
        rep["loop_jump"] = loop_jump(m, out_downbeats(cut["segments"], cut.get("grid", [])), bar / 4 if bar else 0.25)
        cache[key] = (path, rep)
    return cache[key]


def _render(d, info, master, tl, audio_rep, warnings, work, progress, rig_live, poll, want_cuts=False):
    import numpy as np
    opts = options(info)
    _wait_rig(rig_live, poll, progress, 0.15)
    progress(0.15, "syncing the Angles")
    angles = _angles(d, info, tl, warnings, work)
    usable = [a for a in angles.values() if a.get("used") and a["end"] > 0 and a["start"] < tl["duration"]]
    if not usable:
        raise RenderError("no Angle to show (all dropped, missing or outside the Section)")
    s = info["section"]
    grid, grid_source = bar_grid(s, tl["song_start"], tl["duration"])
    di_path = tl["audio"]["di"] or tl["audio"]["rig"]
    di = decode(di_path, tl["take_start"], tl["duration"], 1)[:, 0]
    plain = _plain(grid, tl["duration"], di, usable, angles, warnings)
    # the hooks: the DI's notes against the Record's guitar stem over the Section
    progress(0.2, "finding the hook")
    di_on = onsets(di)
    stem = studio.stems_dir(tl["song_id"]) / "guitar.flac"
    expected = None
    if stem.is_file():
        try:
            expected = onsets(decode(stem, tl["song_start"], tl["duration"], 1)[:, 0])
        except RenderError:
            expected = None

    def level(a, b):
        seg = di[int(a * SR): int(b * SR)].astype(np.float64)
        return float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)) if len(seg) else -120.0
    hooks = rate_hooks(hook_windows(grid, 0.0, tl["duration"]), di_on, expected, _clip_times(di), level)
    cut = plain
    if opts["cut"] == "hook":
        if hooks and not hooks[0]["early"]:
            k = min(int(opts.get("hook_rank") or 0), len(hooks) - 1)
            cut = _hook_cut(hooks[k], grid, tl["duration"], di, di_on, usable, angles)
            if cut["duration"] < LOOP_MIN_S + HOOK_MIN_S:
                cut = plain
        if cut is plain:
            warnings.append("no hook: the Section is too short for one past its first 2 s; rendered straight")
    for a, b, name, src in cut["shots"]:
        ang = angles[name]
        if ang["start"] > src + 1.0 / FPS or ang["end"] < src + (b - a) - 1.0 / FPS:
            warnings.append(f"the {name} Angle doesn't cover {src:.2f}-{src + b - a:.2f} s: its edge frame is held")
    tab = tab_for(info, tl, grid, opts, warnings)
    cache = {"plain": master}
    _wait_rig(rig_live, poll, progress, 0.3)
    progress(0.3, "encoding")
    made, used, tab_rep = _make(d, tl, cut, tab, angles, info, work, cache, progress, rig_live, poll, "short.mp4")
    progress(0.96, "the thumbnail")
    cut_master, cut_rep = _master_for(cut, info, tl, work, cache)
    hook_mid = (cut["shots"][0][0] + cut["shots"][0][1]) / 2 if cut["kind"] == "hook" else None
    thumb = _thumb(d, tl, cut["shots"], angles, cut_master, work, at=hook_mid)
    final_i, final_tp = loudness(path=made)
    if final_tp > CEILING_DBTP:
        warnings.append(f"the AAC's true peak is {final_tp:.2f} dBTP (over {CEILING_DBTP})")
    made.replace(d / "short.mp4")
    report = {
        "take": str(d), "short": str(d / "short.mp4"), "thumb": str(d / "thumb.jpg"), "report": str(d / "short.json"),
        "rendered": time.strftime("%Y-%m-%d %H:%M:%S"), "section": s.get("id") or d.parent.name, "name": s.get("name"),
        "duration": cut["duration"], "frames": int(round(cut["duration"] * FPS)), "size": list(SIZE), "fps": FPS,
        "timeline": {k: v for k, v in tl.items() if k != "audio"},
        "bar_grid": grid_source,
        "options": opts,
        "cut": {"kind": cut["kind"], "segments": cut["segments"], "start": cut["start"], "end": cut["end"],
                "hook": cut.get("hook"), "hooks": hooks[:3], "xfade_s": XFADE_S if cut["kind"] == "hook" else 0.0,
                "loop": cut["kind"] == "hook", "master": cut_rep,
                "grid": [round(float(g), 4) for g in grid if -0.01 <= g <= tl["duration"] + 0.01]},
        "cuts": [{"start": round(a, 4), "end": round(b, 4), "angle": n, "role": angles[n]["role"], "src": round(src, 4)}
                 for a, b, n, src in cut["shots"]],
        "phrases": cut["phrases"],
        "angles": {n: {k: a.get(k) for k in ("role", "used", "reason", "offset", "video_start", "confidence", "method", "ref",
                                                        "start", "end")
                       if a.get(k) is not None} for n, a in angles.items()},
        "audio": audio_rep, "loudness": {"integrated_lufs": round(final_i, 2), "true_peak_dbtp": round(final_tp, 2),
                                          "mono_sum_drop_db": cut_rep.get("mono_sum_drop_db", audio_rep["mono_sum_drop_db"]),
                                          "low_end_share": cut_rep.get("low_end_share", audio_rep["low_end_share"]),
                                          "measured_on": "short.mp4 (AAC)"},
        "encoder": {"kind": used, "codec": VIDEO_CODEC if used == "vaapi" else "h264"},
        "tab": tab_rep,
        "thumbnail": thumb, "warnings": warnings,
        "todo": ["harmonics for phones (plan: low end phones can't play gets harmonics)", "car/subwoofer curve check"],
    }
    if want_cuts:
        progress(0.96, "the three cuts")
        report["test_cuts"] = _test_cuts(d, tl, plain, hooks, grid, di, di_on, usable, angles, tab, info, work, cache,
                                         progress, rig_live, poll, (cut, d / "short.mp4", tab_rep is not None))
    tmp = d / ".short.json.tmp"
    tmp.write_text(json.dumps(report, indent=1) + "\n")
    tmp.replace(d / "short.json")
    progress(0.97, "checking the Short")
    return report


def _make(d, tl, cut, tab, angles, info, work, cache, progress, rig_live, poll, out_name):
    """One cut encoded (its master, its tab overlay). -> (path, encoder, tab report or None)."""
    master, _ = _master_for(cut, info, tl, work, cache)
    overlay, tab_rep = None, None
    if tab:
        text, rep = tab_ass(tab["notes"], cut["segments"], cut["duration"], tab["caption"], tab.get("sub", ""),
                            loop=cut["kind"] == "hook", bar_s=tab.get("bar_s"))
        overlay = work / f"{Path(out_name).stem}.ass"
        overlay.write_text(text)
        tab_rep = {**rep, "caption": tab["caption"], "sub": tab.get("sub", ""), "bars": tab["bars"],
                   "verified": tab["verified"]}
    path, used = _encode(d, tl, cut["shots"], angles, master, work, progress, rig_live, poll, cut["duration"], overlay,
                         out_name)
    return path, used, tab_rep


TEST_CUTS = (("straight", "plain", False), ("hook", "hook", False), ("tab", "hook", True))


def titles(section):
    """Three titles for YouTube Studio's title test (the song's tags, else the Section's name)."""
    try:
        import youtube
        m = youtube.metadata(section, youtube.record_tags(section.get("record", "")))
    except Exception:  # noqa: BLE001
        name = section.get("name") or "this"
        return [name, f"{name} on a seven-string", f"Can I play {name}?"]
    part = f" {m['part'].lower()}" if m.get("part") else ""
    who = section.get("guitarist") or m["artist"]
    return [m["title"], f"{m['song']}{part} on a seven-string", f"Can I play {who}'s {m['song']}{part}?"]


def _test_cuts(d, tl, plain, hooks, grid, di, di_on, usable, angles, tab, info, work, cache, progress, rig_live, poll, main):
    """Three cuts of the Short for A/B and title tests (D101): straight (D58's), hook-first, and
    hook-first with the tab. The one the main Short already is gets hard-linked, not encoded again.
    -> {"dir", "cuts": [{"name", "file", "thumb", "duration", "encoder", "wall_s"}], "titles"}."""
    out_dir = d / "cuts"
    out_dir.mkdir(exist_ok=True)
    hook = _hook_cut(hooks[0], grid, tl["duration"], di, di_on, usable, angles) if hooks and not hooks[0]["early"] else None
    main_cut, main_path, main_tab = main
    rows = []
    for name, kind, with_tab in TEST_CUTS:
        cut = plain if kind == "plain" or hook is None else hook
        t0 = time.monotonic()
        dst = out_dir / f"{name}.mp4"
        dst.unlink(missing_ok=True)
        has_tab = bool(with_tab and tab)
        same = cut["kind"] == main_cut["kind"] and cut["segments"] == main_cut["segments"] and has_tab == main_tab
        if same and Path(main_path).is_file():
            os.link(main_path, dst)
            used = "same as short.mp4"
        else:
            path, used, _ = _make(d, tl, cut, tab if with_tab else None, angles, info, work, cache, progress, rig_live, poll,
                                  f"cut-{name}.mp4")
            path.replace(dst)
        master, _ = _master_for(cut, info, tl, work, cache)
        mid = (cut["shots"][0][0] + cut["shots"][0][1]) / 2 if cut["kind"] == "hook" else None
        th = _thumb(d, tl, cut["shots"], angles, master, work, at=mid, out=out_dir / f"{name}.jpg")
        rows.append({"name": name, "file": str(dst), "thumb": str(out_dir / f"{name}.jpg"), "cut": cut["kind"],
                     "tab": has_tab, "duration": cut["duration"], "encoder": used,
                     "wall_s": round(time.monotonic() - t0, 2), "thumbnail": th})
    out = {"dir": str(out_dir), "cuts": rows, "titles": titles(info["section"])}
    (out_dir / "cuts.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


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
        elif cmd == "cuts" and len(argv) == 3:
            r = render(argv[2], progress=lambda f, note="": print(f"\r{round(100 * f):3d} % {note:30s}", end="", flush=True),
                       cuts=True)
            print("\n" + json.dumps(r["test_cuts"], indent=1))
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
