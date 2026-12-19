# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""QC: check a rendered Short for everything that would embarrass the owner on YouTube, before
anything leaves the laptop (experiments D77).

render.py makes <take>/short.mp4 and short.json; right after, in the same quiet job, this writes
<take>/qc.json:

  {"ok": bool, "rule": RULE, "checks": [{"id", "label", "level": "ok"|"warn"|"fail", "value",
   "limit", "detail", "fix", "fix_kind", ...}], "problems": [labels of the fails], ...}

`ok` is false when any check fails (or the checking itself couldn't run). Nothing here uploads:
GuitarMood's SHORT preview shows the list, and UPLOAD (always private) asks again on a fail.

What it checks, and on what:
  format      short.mp4 is 1080x1920 portrait, 60 fps, H.264 + AAC (render.SIZE, render.FPS)
  duration    the Short against its Section (first note to end), and under YouTube's 60 s
  loudness    integrated LUFS of short.mp4 against render.TARGET_LUFS
  true_peak   true peak of short.mp4 against render.CEILING_DBTP
  clipping    the DI's input clipping over the Short (the interface's gain), and short.mp4's own
  balance     the guitar over the Backing, measured in the master (preview.wav: the master minus
              the Backing fitted to it), against what the render meant (OVER_RECORD_DB)
  silence     gaps in short.mp4's sound, and dropouts (runs of exact zeros) in the Rig Print and DI
  edges       the last note cut off at the end, or a note already ringing at the start (warn only)
  per Angle shown in the Short:
  sync:A      render's sync (by sound, or the recorder's clock) and its confidence, and the
              Angle's sync measured again on each shot (drift over the Short)
  frozen:A    runs of identical frames in the Short while A is on screen
  black:A     black frames while A is on screen
  dropped:A   gaps in A's own frame timestamps over what's shown (frames the camera never sent)
  the hook (D101), on every cut:
  hook_sound  silence at the start: no sound within 0.25 s warns, 0.5 s fails
  hook_guitar the guitar heard within 2 s (the DI), and a close camera (Fretboard or Picking) on screen
              within 2 s when there is one
  count_in    an audible count-in: evenly spaced clicks before the guitar's first note
  loop_seam   the hook cut loops: the level jump (last 0.25 s against the first) and the beat jump
              (the beat's phase over the 3 s before the seam against the 3 s after) where it replays
  tab         the tab overlay drawn from bars not yet checked by ear in NOTES
A fix that's a render setting carries fix_kind "render_with" and "set" (take.json "short" options):
one tap renders it again that way.

Every ffmpeg here runs at idle priority (chrt -i 0, nice 19, idle I/O) on one thread, and the
video scan is SIGSTOPped while the rig is live, like render's encode (D66).

  uv run qc.py check TAKE_DIR      check the Short now (waits while the rig is live), print the verdict
  uv run qc.py show TAKE_DIR       the saved verdict (qc.json)
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import studio  # noqa: E402

RULE = 2  # which checks and thresholds made a verdict; a new rule = a verdict worth redoing

# ---------------------------------------------------------------- thresholds (D77 says where each comes from)
LUFS_WARN, LUFS_FAIL = 1.0, 2.0          # |integrated - TARGET_LUFS| in LU; render lands within 0.2 (D58)
TP_WARN_OVER, TP_FAIL = 0.2, 0.0         # warn over CEILING_DBTP + 0.2 (AAC adds ~0.3, D58); fail over 0 dBTP
DURATION_TOL_S = 0.1                     # the Short against first note -> end (render cuts whole frames)
SHORT_STOP_FAIL_S = 0.5                  # shorter than the Section by this: the Take stopped early
YOUTUBE_MAX_S = 60.0                     # over this a Content ID claim blocks a Short (youtube.MAX_SECONDS)
DI_CLIP_LEVEL, CLIP_RUN = 0.998, 3       # an input clip: >= 3 samples in a row at full scale
DI_CLIP_FAIL = 10                        # clip events over the Short: warn from 1, fail from this
MP4_CLIP_FAIL = 1                        # samples at full scale in the delivered AAC
BALANCE_WARN_DB, BALANCE_FAIL_DB = 1.5, 3.0  # measured guitar-over-Backing against the render's intent
BURIED_DB, BLARING_DB = -4.0, 9.0        # the guitar under / over the Backing by this reads as a mistake
SILENCE_DBFS, SILENCE_WARN_S, SILENCE_FAIL_S = -60.0, 0.1, 0.3  # 10 ms blocks of short.mp4
DROPOUT_MIN_S, DROPOUT_MAX_S, DROPOUT_AROUND_DBFS = 0.001, 0.2, -40.0  # exact zeros between loud audio
EDGE_REL_DB, EDGE_TAIL_S = -10.0, 0.1    # the DI this close to its loud level at the very end = a cut note
SYNC_WARN_CONF = 20.0                    # sigmas: D58's noisy room read 46-48, clean 313-333; render needs 8
DRIFT_WARN_S, DRIFT_FAIL_S = 1.0 / 60, 2.0 / 60  # a shot's own sync off by 1 / 2 frames
DRIFT_WINDOW_S, DRIFT_MAX_LAG_S = 6.0, 0.25
SCAN_SIZE = (270, 480)                   # the video scan's frame (a quarter of 1080x1920, area-averaged)
BLACK_LUMA, BLACK_SHARE = 24, 0.98       # a black frame: 98 % of its pixels under luma 24 (TV black is 16)
BLACK_FAIL_S = 0.1                       # black this long fails; a shorter flash warns
FREEZE_DIFF = 0.08                       # mean |luma difference| under this = the same frame again (D77)
FREEZE_WARN_S, FREEZE_FAIL_S = 0.5, 1.0  # a frozen picture this long
GAP_WARN_S, GAP_FAIL_S = 0.1, 0.25       # the longest hole in an Angle's frame timestamps
GAP_MISSING_WARN = 0.01                  # or this share of its frames missing
SHOT_SIZE = (180, 320)                   # the preview's filmstrip: one frame per shot
HOOK_SOUND_WARN_S, HOOK_SOUND_FAIL_S = 0.25, 0.5  # the Short's first sound (within HOOK_REL_DB of its loud level)
HOOK_REL_DB = -20.0
HOOK_GUITAR_S = 2.0                      # the guitar heard, and a close camera shown, by this (D101, market-gaps idea 2)
GUITAR_REL_DB = -18.0                    # the DI this close to its loud level = the guitar plays
COUNT_IN_CLICKS, COUNT_IN_CV = 2, 0.15   # this many clicks, evenly spaced (gaps' spread / mean), before the guitar
COUNT_IN_GAP_S = (0.2, 1.5)              # a count-in's click every beat: 40-300 bpm
COUNT_IN_FLOOR_DB = -30.0                # and near-silence between the clicks (not a drum intro)
SEAM_WARN_DB, SEAM_FAIL_DB = 3.0, 6.0    # the loop seam's level jump (a beat each side) over its downbeats' median jump
SEAM_BEAT_WARN_MS, SEAM_BEAT_FAIL_MS = 30.0, 60.0  # the beat's phase across the seam
SEAM_WINDOW_S = 3.0

QUIET_ENV = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1"}


def quiet():
    """The prefix for every heavy process here: idle CPU class, nice 19, idle I/O."""
    pre = ["chrt", "-i", "0"] if shutil.which("chrt") else []
    return [*pre, "nice", "-n", "19", *(["ionice", "-c3"] if shutil.which("ionice") else [])]


def _env():
    return {**os.environ, **QUIET_ENV}


class QCError(Exception):
    pass


# ---------------------------------------------------------------- the verdict
def item(cid, label, level, value=None, limit=None, detail="", fix="", fix_kind="", **extra):
    """One check. fix_kind says which button fixes it: "render" (render again), "render_without"
    (render again without extra["angle"]), "refilm" (record the Take again), "studio" (move the
    Section's markers), "" (nothing to do)."""
    return {"id": cid, "label": label, "level": level, "value": value, "limit": limit, "detail": detail,
            "fix": fix, "fix_kind": fix_kind, **extra}


def verdict(checks, **extra):
    """-> the qc.json dict: ok, rule, checks (fails first, then warns, then the rest), problems."""
    order = {"fail": 0, "warn": 1, "ok": 2}
    checks = sorted(checks, key=lambda c: order.get(c["level"], 3))
    return {"ok": not any(c["level"] == "fail" for c in checks), "rule": RULE,
            "problems": [c["label"] for c in checks if c["level"] == "fail"],
            "warnings": [c["label"] for c in checks if c["level"] == "warn"],
            "checks": checks, **extra}


def clock(t):
    """Seconds in the Short -> "0:14"."""
    t = max(0.0, float(t))
    return f"{int(t // 60)}:{int(t % 60):02d}"


def _level(x, warn, fail):
    return "fail" if x >= fail else "warn" if x >= warn else "ok"


# ---------------------------------------------------------------- the checks (pure: measured numbers in, items out)
def check_format(p, size=None, fps=None, codec="h264"):
    size, fps = size or render.SIZE, fps or render.FPS
    v, a = p.get("video"), p.get("audio")
    if not v:
        return item("format", "No picture", "fail", None, f"{size[0]}x{size[1]}", "short.mp4 has no video stream",
                    "Render it again", "render")
    w, h = (v["height"], v["width"]) if v.get("rotation") in (90, 270) else (v["width"], v["height"])
    bad = []
    if (w, h) != tuple(size):
        bad.append(f"{w}x{h}" + (" (landscape)" if w > h else "") + f", not {size[0]}x{size[1]}")
    if abs(v.get("fps", 0) - fps) > 0.05:
        bad.append(f"{v.get('fps', 0):.2f} fps, not {fps}")
    if v.get("codec") != codec:
        bad.append(f"video {v.get('codec')}, not {codec}")
    if not a:
        bad.append("no sound")
    elif a.get("codec") != "aac":
        bad.append(f"sound {a.get('codec')}, not aac")
    value = f"{w}x{h} {v.get('fps', 0):.2f} fps"
    if bad:
        return item("format", "Wrong picture format", "fail", value, f"{size[0]}x{size[1]} {fps} fps", "; ".join(bad),
                    "Render it again: the render makes 1080x1920 at 60 fps", "render")
    return item("format", "Picture format", "ok", value, f"{size[0]}x{size[1]} {fps} fps",
                f"vertical 9:16, 60 fps, {'H.264' if codec == 'h264' else codec.upper()} + AAC")


def check_duration(seconds, expected):
    """seconds: short.mp4's length; expected: the Section's first note to its end."""
    lim = f"{expected:.2f} s" if expected else "-"
    if seconds is None:
        return item("duration", "Length unknown", "fail", None, lim, "ffprobe couldn't read short.mp4", "Render it again", "render")
    if seconds > YOUTUBE_MAX_S:
        return item("duration", "Too long for a Short", "fail", round(seconds, 2), f"{YOUTUBE_MAX_S:.0f} s",
                    f"{seconds:.1f} s: over {YOUTUBE_MAX_S:.0f} s, any Content ID claim blocks it worldwide",
                    "Make the Section shorter in STUDIO, then render again", "studio")
    if expected and seconds < expected - SHORT_STOP_FAIL_S:
        return item("duration", "The Short ends early", "fail", round(seconds, 2), lim,
                    f"{seconds:.1f} s of the Section's {expected:.1f} s: the Take stopped {expected - seconds:.1f} s before its end",
                    "Record the Take again and let it play to the Section's end", "refilm")
    if expected and abs(seconds - expected) > DURATION_TOL_S:
        return item("duration", "Length off", "warn", round(seconds, 2), lim,
                    f"{seconds:.2f} s, the Section is {expected:.2f} s", "Render it again", "render")
    if not render.SHORT_S <= seconds <= render.LONG_S:
        return item("duration", "Length", "warn", round(seconds, 2), f"{render.SHORT_S:.0f}-{render.LONG_S:.0f} s",
                    f"{seconds:.1f} s: Shorts do best at {render.SHORT_S:.0f}-{render.LONG_S:.0f} s", "")
    return item("duration", "Length", "ok", round(seconds, 2), lim, f"{seconds:.1f} s, the whole Section")


def check_loudness(lufs, target=None):
    target = render.TARGET_LUFS if target is None else target
    lim = f"{target:.0f} LUFS ±{LUFS_WARN:.0f}"
    if lufs is None or lufs == float("-inf"):
        return item("loudness", "No sound", "fail", None, lim, "short.mp4 is silent", "Render it again", "render")
    off = lufs - target
    lvl = _level(abs(off), LUFS_WARN, LUFS_FAIL)
    if lvl == "ok":
        return item("loudness", "Loudness", "ok", round(lufs, 1), lim, f"{lufs:.1f} LUFS")
    word = "too quiet" if off < 0 else "too loud"
    return item("loudness", f"Sound {word}", lvl, round(lufs, 1), lim,
                f"{lufs:.1f} LUFS, {abs(off):.1f} LU {'under' if off < 0 else 'over'} YouTube's {target:.0f}"
                + (": it will sound weak next to other Shorts" if off < 0 else ": YouTube turns it down and the limiter squashed it"),
                "Render it again (the master aims at -14 LUFS)", "render")


def check_true_peak(tp, ceiling=None):
    ceiling = render.CEILING_DBTP if ceiling is None else ceiling
    lim = f"{ceiling:.1f} dBTP"
    if tp is None or tp == float("-inf"):
        return item("true_peak", "Peaks", "ok", None, lim, "silent")
    if tp > TP_FAIL:
        return item("true_peak", "Peaks clip", "fail", round(tp, 2), lim,
                    f"true peak {tp:+.1f} dBTP: over 0, phones play it distorted", "Render it again", "render")
    if tp > ceiling + TP_WARN_OVER:
        return item("true_peak", "Peaks high", "warn", round(tp, 2), lim, f"true peak {tp:+.1f} dBTP (aim under {ceiling:.0f})",
                    "Render it again", "render")
    return item("true_peak", "Peaks", "ok", round(tp, 2), lim, f"true peak {tp:+.1f} dBTP")


def clip_events(x, level=DI_CLIP_LEVEL, run=CLIP_RUN):
    """Runs of >= `run` samples at |x| >= level (any channel). -> [(start sample, length)]."""
    import numpy as np
    x = np.asarray(x)
    hot = (np.abs(x) >= level).any(axis=1) if x.ndim > 1 else np.abs(x) >= level
    if not hot.any():
        return []
    d = np.diff(np.concatenate([[0], hot.astype(np.int8), [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(int(a), int(b - a)) for a, b in zip(starts, ends) if b - a >= run]


def check_clipping(di_events, mp4_hot, rate=render.SR, first_at=None):
    """di_events: clip runs in the DI over the Short (None: no DI); mp4_hot: samples at full scale in
    the decoded short.mp4."""
    n = len(di_events or [])
    at = f" (first at {clock(first_at if first_at is not None else di_events[0][0] / rate)})" if n else ""
    if mp4_hot >= MP4_CLIP_FAIL:
        return item("clipping", "The sound clips", "fail", mp4_hot, "0 samples",
                    f"{mp4_hot} samples at full scale in short.mp4", "Render it again", "render")
    if n >= DI_CLIP_FAIL:
        return item("clipping", "The guitar input clipped", "fail", n, f"under {DI_CLIP_FAIL}",
                    f"the DI clipped {n} times{at}: the interface's input gain is too high",
                    "Turn the Scarlett's input gain down a notch, then record the Take again", "refilm")
    if n:
        return item("clipping", "The guitar input clipped", "warn", n, f"under {DI_CLIP_FAIL}",
                    f"the DI clipped {n} time{'s' if n > 1 else ''}{at}",
                    "Turn the Scarlett's input gain down a notch before the next Take", "")
    return item("clipping", "Clipping", "ok", 0, f"under {DI_CLIP_FAIL}",
                "no clipping" + (" (no DI to check the input)" if di_events is None else ""))


def check_balance(measured, intent, source=""):
    """measured: the guitar over the Backing in the master (dB, None if it couldn't be measured);
    intent: what the render set (the Record's ratio + OVER_RECORD_DB)."""
    lim = f"{intent:+.1f} dB" if intent is not None else "-"
    if measured is None:
        return item("balance", "Guitar balance unknown", "warn", None, lim,
                    "couldn't measure the guitar against the Backing" + (f" ({source})" if source else ""), "")
    if intent is not None:
        off = measured - intent
        lvl = _level(abs(off), BALANCE_WARN_DB, BALANCE_FAIL_DB)
        if lvl != "ok":
            return item("balance", "Guitar " + ("too quiet" if off < 0 else "too loud") + " against the song", lvl,
                        round(measured, 1), lim, f"the guitar sits {measured:+.1f} dB over the Backing; the render meant {intent:+.1f}",
                        "Render it again", "render")
    if measured < BURIED_DB:
        return item("balance", "Guitar buried", "warn", round(measured, 1), lim,
                    f"the guitar sits {-measured:.1f} dB under the Backing" + (f" ({source})" if source else ""), "")
    if measured > BLARING_DB:
        return item("balance", "Guitar drowns the song", "warn", round(measured, 1), lim,
                    f"the guitar sits {measured:.1f} dB over the Backing" + (f" ({source})" if source else ""), "")
    return item("balance", "Guitar balance", "ok", round(measured, 1), lim,
                f"the guitar {measured:+.1f} dB over the Backing" + (f" ({source})" if source else ""))


def runs(mask, min_len=1):
    """True runs in a boolean array -> [(start index, length)]."""
    import numpy as np
    m = np.asarray(mask, bool)
    if not m.any():
        return []
    d = np.diff(np.concatenate([[0], m.astype(np.int8), [0]]))
    a, b = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(int(i), int(j - i)) for i, j in zip(a, b) if j - i >= min_len]


def silent_spans(x, rate=render.SR, block_s=0.01, floor_dbfs=SILENCE_DBFS):
    """Blocks of 10 ms under floor_dbfs (RMS, the louder channel) -> [(start s, seconds)]."""
    import numpy as np
    x = np.asarray(x, np.float64)
    x = x[:, None] if x.ndim == 1 else x
    hop = max(1, int(rate * block_s))
    n = len(x) // hop
    if not n:
        return []
    rms = np.sqrt((x[: n * hop].reshape(n, hop, -1) ** 2).mean(axis=1)).max(axis=1)
    quiet_ = rms < 10 ** (floor_dbfs / 20)
    return [(i * block_s, k * block_s) for i, k in runs(quiet_)]


def dropouts(x, rate=render.SR):
    """Runs of exact digital zeros (every channel) DROPOUT_MIN_S-DROPOUT_MAX_S long with loud audio on
    both sides: a cut in a recording (an xrun), not a gate closing. -> [(start s, seconds)]."""
    import numpy as np
    x = np.asarray(x)
    x = x[:, None] if x.ndim == 1 else x
    zero = (x == 0).all(axis=1)
    out, around = [], int(0.02 * rate)
    thr = 10 ** (DROPOUT_AROUND_DBFS / 20)
    for i, k in runs(zero, max(1, int(DROPOUT_MIN_S * rate))):
        if k > DROPOUT_MAX_S * rate or i < around or i + k + around > len(x):
            continue
        before = np.sqrt(np.mean(x[i - around: i].astype(np.float64) ** 2))
        after = np.sqrt(np.mean(x[i + k: i + k + around].astype(np.float64) ** 2))
        if before > thr and after > thr:
            out.append((i / rate, k / rate))
    return out


def check_silence(gaps, cuts_by_part):
    """gaps: silent spans of short.mp4 [(start s, seconds)]; cuts_by_part: {"Rig Print": [...], "DI": [...]}
    dropouts, in Short time."""
    long_ = [g for g in gaps if g[1] >= SILENCE_FAIL_S]
    if long_:
        t, s = max(long_, key=lambda g: g[1])
        return item("silence", "The sound drops out", "fail", round(s, 2), f"under {SILENCE_FAIL_S} s",
                    f"silent for {s:.1f} s at {clock(t)}" + (f" (and {len(long_) - 1} more)" if len(long_) > 1 else ""),
                    "Render it again; if it's still there, the Take has a gap: record it again", "render", at=round(t, 2))
    for part, spans in cuts_by_part.items():
        if spans:
            t, s = spans[0]
            return item("silence", f"A cut in the {part}", "fail", len(spans), "0",
                        f"{len(spans)} dropout{'s' if len(spans) > 1 else ''} in the {part}, the first {1000 * s:.0f} ms at {clock(t)} "
                        "(an xrun while recording)", "Record the Take again", "refilm", at=round(t, 2))
    short = [g for g in gaps if g[1] >= SILENCE_WARN_S]
    if short:
        t, s = short[0]
        return item("silence", "A short silence", "warn", round(s, 2), f"under {SILENCE_WARN_S} s",
                    f"{1000 * s:.0f} ms of silence at {clock(t)}: a stop in the song, or a gap", "")
    return item("silence", "No gaps", "ok", 0, f"under {SILENCE_WARN_S} s", "no silence or dropout")


def check_edges(tail_rel_db, after_rel_db, head_rel_db):
    """The DI's level (dB under its loud level over the Short) in the Short's last EDGE_TAIL_S, just
    after the Short ends, and just before it starts. None: not measured."""
    lim = f"under {EDGE_REL_DB:.0f} dB"
    if tail_rel_db is not None and after_rel_db is not None and tail_rel_db > EDGE_REL_DB and after_rel_db > EDGE_REL_DB:
        return item("edges", "The last note is cut off", "warn", round(tail_rel_db, 1), lim,
                    "the guitar is still ringing when the Short ends",
                    "In STUDIO, move the Section's end to after the note, then render again", "studio")
    if head_rel_db is not None and head_rel_db > EDGE_REL_DB:
        return item("edges", "Starts mid-note", "warn", round(head_rel_db, 1), lim,
                    "a note is already ringing when the Short starts",
                    "In STUDIO, move the Section's first note earlier, then render again", "studio")
    if tail_rel_db is None and head_rel_db is None:
        return item("edges", "Start and end", "ok", None, lim, "no DI to check them")
    return item("edges", "Start and end", "ok", None, lim, "starts on the first note, the last note isn't cut")


def check_sync(name, a, shown, drifts, others):
    """a: short.json's entry for the Angle; shown: seconds on screen; drifts: [(Short time, lag s,
    confidence)] measured per shot; others: how many other Angles could replace it."""
    label = f"{name.title()} camera"
    if not shown:
        return item(f"sync:{name}", f"{label} sync", "ok", None, None, "not shown in the Short", angle=name)
    fix_kind = "render_without" if others else "refilm"
    fix = (f"Render again without the {name.title()} camera" if others
           else "Record again with the camera's mic on and closer to the amp or headphones")
    conf = a.get("confidence")
    if a.get("method") == "clock":
        return item(f"sync:{name}", f"{label} may be out of sync", "fail", conf, f"{render.SYNC_MIN_CONF:.0f}σ",
                    f"its sound didn't match the Take{f' (confidence {conf:.0f}σ)' if conf else ''}: placed by its recorder's clock, "
                    "maybe frames off (fingers and picking won't match the sound)", fix, fix_kind, angle=name)
    good = [d for d in drifts if d[2] >= render.SYNC_MIN_CONF]
    worst = max(good, key=lambda d: abs(d[1])) if good else None
    if worst and abs(worst[1]) >= DRIFT_FAIL_S:
        return item(f"sync:{name}", f"{label} drifts out of sync", "fail", round(1000 * worst[1], 1), f"{1000 * DRIFT_FAIL_S:.0f} ms",
                    f"{1000 * abs(worst[1]):.0f} ms off at {clock(worst[0])} ({abs(worst[1]) * render.FPS:.1f} frames): "
                    "its clock drifts from the rig's", fix, fix_kind, angle=name, at=round(worst[0], 2))
    if conf is not None and conf < SYNC_WARN_CONF:
        return item(f"sync:{name}", f"{label} sync is weak", "warn", conf, f"{SYNC_WARN_CONF:.0f}σ",
                    f"its sound matched the Take only weakly ({conf:.0f}σ): check that fingers and picking match the sound",
                    fix, fix_kind, angle=name)
    if worst and abs(worst[1]) >= DRIFT_WARN_S:
        return item(f"sync:{name}", f"{label} drifts a frame", "warn", round(1000 * worst[1], 1), f"{1000 * DRIFT_FAIL_S:.0f} ms",
                    f"{1000 * abs(worst[1]):.0f} ms off at {clock(worst[0])}", fix, fix_kind, angle=name, at=round(worst[0], 2))
    d = f", within {1000 * max(abs(x[1]) for x in good):.0f} ms on every shot" if good else ""
    return item(f"sync:{name}", f"{label} sync", "ok", conf, f"{SYNC_WARN_CONF:.0f}σ",
                f"synced by its sound ({conf:.0f}σ){d}" if conf is not None else f"synced{d}", angle=name)


def check_frozen(name, spans, shown, others):
    label = f"{name.title()} camera"
    if not shown:
        return item(f"frozen:{name}", f"{label} picture", "ok", None, None, "not shown in the Short", angle=name)
    long_ = max(spans, key=lambda s: s[1]) if spans else None
    if not long_ or long_[1] < FREEZE_WARN_S:
        return item(f"frozen:{name}", f"{label} picture", "ok", 0, f"under {FREEZE_WARN_S} s", "never freezes", angle=name)
    t, s = long_
    lvl = "fail" if s >= FREEZE_FAIL_S else "warn"
    return item(f"frozen:{name}", f"{label} froze", lvl, round(s, 2), f"under {FREEZE_WARN_S} s",
                f"froze for {s:.1f} s at {clock(t)}" + (f" ({len(spans)} times)" if len(spans) > 1 else ""),
                f"Record again, or render again without the {name.title()} camera" if others else "Record the Take again",
                "render_without" if others else "refilm", angle=name, at=round(t, 2))


def check_black(name, spans, shown, others):
    label = f"{name.title()} camera"
    if not shown:
        return item(f"black:{name}", f"{label} black frames", "ok", None, None, "not shown in the Short", angle=name)
    if not spans:
        return item(f"black:{name}", f"{label} black frames", "ok", 0, "none", "no black frames", angle=name)
    t, s = max(spans, key=lambda x: x[1])
    lvl = "fail" if s >= BLACK_FAIL_S else "warn"
    return item(f"black:{name}", f"{label} goes black", lvl, round(s, 2), "none",
                f"black for {s:.2f} s at {clock(t)}" + (f" ({len(spans)} times)" if len(spans) > 1 else ""),
                f"Record again, or render again without the {name.title()} camera" if others else "Record the Take again",
                "render_without" if others else "refilm", angle=name, at=round(t, 2))


def check_dropped(name, gaps, shown_frames, shown, others):
    """gaps: [(Short time, seconds, frames missing)] in the Angle's timestamps over what's shown."""
    label = f"{name.title()} camera"
    if not shown:
        return item(f"dropped:{name}", f"{label} frames", "ok", None, None, "not shown in the Short", angle=name)
    if gaps is None:
        return item(f"dropped:{name}", f"{label} frames", "ok", None, None, "its timestamps couldn't be read", angle=name)
    missing = sum(g[2] for g in gaps)
    share = missing / max(1, shown_frames + missing)
    worst = max(gaps, key=lambda g: g[1]) if gaps else None
    lim = f"under {1000 * GAP_WARN_S:.0f} ms"
    fix = f"Record again (or render again without the {name.title()} camera)" if others else "Record the Take again"
    kind = "render_without" if others else "refilm"
    if worst and worst[1] >= GAP_FAIL_S:
        return item(f"dropped:{name}", f"{label} dropped frames", "fail", round(worst[1], 3), lim,
                    f"{missing} frames never arrived; the longest hole is {1000 * worst[1]:.0f} ms at {clock(worst[0])} (a visible stutter)",
                    fix, kind, angle=name, at=round(worst[0], 2))
    if (worst and worst[1] >= GAP_WARN_S) or share >= GAP_MISSING_WARN:
        return item(f"dropped:{name}", f"{label} dropped frames", "warn", round(worst[1], 3) if worst else 0, lim,
                    f"{missing} frames never arrived ({100 * share:.1f} %)" + (f", the longest hole {1000 * worst[1]:.0f} ms at {clock(worst[0])}" if worst else ""),
                    fix, kind, angle=name, at=round(worst[0], 2) if worst else None)
    return item(f"dropped:{name}", f"{label} frames", "ok", missing, lim,
                "every frame arrived" if not missing else f"{missing} frames missing, none long", angle=name)


# ---------------------------------------------------------------- the hook (D101)
def _with(set_, button, fix):
    """A one-tap fix that's a render setting: take.json "short" options `set_`, then render again."""
    return {"fix": fix, "fix_kind": "render_with", "set": set_, "button": button}


def _another_hook(rank):
    return _with({"cut": "hook", "hook_rank": int(rank or 0) + 1}, "TRY ANOTHER HOOK",
                 "Render it again opening on the next best hook")


HOOK_FIRST = ({"cut": "hook", "hook_rank": 0}, "RENDER HOOK-FIRST", "Render it again opening on the Take's best 1-2 s")


def check_hook_sound(first_s, kind="plain", rank=0):
    """first_s: when the Short's sound first comes within HOOK_REL_DB of its loud level (None: never)."""
    lim = f"under {HOOK_SOUND_WARN_S:.2f} s"
    fix = _another_hook(rank) if kind == "hook" else _with(*HOOK_FIRST)
    if first_s is None or first_s >= HOOK_SOUND_FAIL_S:
        return item("hook_sound", "It starts silent", "fail", None if first_s is None else round(first_s, 2), lim,
                    ("no sound at all" if first_s is None else f"{first_s:.2f} s of near-silence before the first sound")
                    + ": viewers swipe away in the first second", **fix)
    if first_s >= HOOK_SOUND_WARN_S:
        return item("hook_sound", "It starts quietly", "warn", round(first_s, 2), lim,
                    f"{first_s:.2f} s before the sound comes in", **fix)
    return item("hook_sound", "Sound from the start", "ok", round(first_s, 2), lim, f"sound at {first_s:.2f} s")


def check_hook_guitar(heard_s, close_s, has_close, kind="plain", rank=0):
    """heard_s: when the guitar (the DI) first plays in the Short (None: never); close_s: when a close
    camera (Fretboard or Picking) is first on screen (None: never); has_close: the Take has one."""
    lim = f"by {HOOK_GUITAR_S:.0f} s"
    fix = _another_hook(rank) if kind == "hook" else _with(*HOOK_FIRST)
    if heard_s is None or heard_s > HOOK_GUITAR_S:
        return item("hook_guitar", "No guitar in the first 2 s", "fail", None if heard_s is None else round(heard_s, 2), lim,
                    "the guitar isn't heard " + ("at all" if heard_s is None else f"until {heard_s:.1f} s")
                    + ": a guitar Short has to show the playing straight away", **fix)
    if has_close and (close_s is None or close_s > HOOK_GUITAR_S):
        return item("hook_guitar", "The hands come late", "warn", None if close_s is None else round(close_s, 2), lim,
                    "the first 2 s show only the wide shot" + (f"; the hands come at {close_s:.1f} s" if close_s is not None else ""),
                    **(_with(*HOOK_FIRST) if kind != "hook" else {"fix": "", "fix_kind": ""}))
    return item("hook_guitar", "Guitar from the start", "ok", round(heard_s, 2), lim,
                f"the guitar plays at {heard_s:.2f} s" + (f", the hands on screen at {close_s:.1f} s" if close_s is not None else ""))


def count_in_clicks(onset_times, guitar_from, x=None, rate=render.SR):
    """Clicks before the guitar: the onsets before guitar_from - 0.05 s when there are COUNT_IN_CLICKS
    or more of them, evenly spaced a beat apart (a stick count, a click), with near-silence between
    them (x, the Short's sound: its quietest third before the guitar under COUNT_IN_FLOOR_DB of its
    loud level), so a drum intro isn't one. -> their times, or []."""
    import numpy as np
    t = np.sort(np.asarray([v for v in onset_times if v < guitar_from - 0.05], float))
    if len(t) < COUNT_IN_CLICKS:
        return []
    gaps = np.diff(t)
    if not (COUNT_IN_GAP_S[0] <= float(np.mean(gaps)) <= COUNT_IN_GAP_S[1]
            and (len(gaps) < 2 or float(np.std(gaps) / np.mean(gaps)) <= COUNT_IN_CV)):
        return []
    if x is not None:
        y = np.asarray(x, np.float64)
        y = y.mean(axis=1) if y.ndim > 1 else y
        hop = int(0.01 * rate)
        n = len(y) // hop
        rms = np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) if n else np.zeros(1)
        k = max(1, int(guitar_from / 0.01))
        floor_ = float(np.percentile(rms[:k], 33)) if k <= len(rms) else 0.0
        if floor_ > float(np.percentile(rms, 95)) * 10 ** (COUNT_IN_FLOOR_DB / 20):
            return []
    return [round(float(v), 3) for v in t]


def check_count_in(clicks, kind="plain", rank=0):
    if not clicks:
        return item("count_in", "No count-in", "ok", 0, "none", "nothing clicks before the guitar")
    fix = _with(*HOOK_FIRST) if kind != "hook" else _another_hook(rank)
    return item("count_in", "A count-in is heard", "warn" if len(clicks) < 3 else "fail", len(clicks), "none",
                f"{len(clicks)} clicks before the guitar comes in (from {clock(clicks[0])}): the count-in made it into the Short",
                **fix, at=clicks[0])


def beat_phase(x, rate, beat, hop_s=0.005):
    """The beat's phase in a stretch of sound (s, 0..beat): the comb of beats that lands on the most
    onset energy (spectral flux). -> (phase s, confidence: the best comb's energy over the mean comb's)."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    x = np.asarray(x, np.float32)
    hop, win = max(1, int(rate * hop_s)), 1024
    if len(x) < win * 2 or beat <= 0:
        return None, 0.0
    frames = sliding_window_view(x, win)[::hop]
    mag = np.log1p(100 * np.abs(np.fft.rfft(frames * np.hanning(win).astype(np.float32), axis=1)))
    flux = np.concatenate([[0.0], np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)])
    t = (np.arange(len(flux)) * hop + win / 2) / rate
    steps = max(4, int(beat / hop_s))
    scores = []
    for k in range(steps):
        ph = k * beat / steps
        d = np.abs(((t - ph + beat / 2) % beat) - beat / 2)
        scores.append(float(flux[d <= 1.5 * hop_s].sum()))
    scores = np.asarray(scores)
    i = int(np.argmax(scores))
    return i * beat / steps, float(scores[i] / (scores.mean() + 1e-9))


def seam_beat_jump_ms(mix, rate, beat, window_s=SEAM_WINDOW_S):
    """The beat's phase over the window before the loop seam (the Short's end) against the window
    after it (its start), on the sound as it plays when it loops. -> (ms, confidence) or (None, 0)."""
    import numpy as np
    k = int(window_s * rate)
    m = np.asarray(mix, np.float32)
    m = m.mean(axis=1) if m.ndim > 1 else m
    if len(m) < 2 * k or beat <= 0:
        return None, 0.0
    before, after = m[-k:], m[:k]
    p0, c0 = beat_phase(before, rate, beat)
    p1, c1 = beat_phase(after, rate, beat)
    if p0 is None or p1 is None:
        return None, 0.0
    # in loop time: `before` runs -window_s..0 and `after` 0..window_s; their phases in that time
    d = ((p1 - (p0 - window_s)) % beat)
    d = min(d, beat - d)
    return round(1000 * d, 1), round(min(c0, c1), 2)


def check_loop_seam(jump, beat_jump_ms, kind="plain", rank=0, beat_conf=0.0):
    """The hook cut ends on a downbeat that loops into its own start: the level there (jump:
    render.loop_jump, its excess over the Short's own downbeats) and the beat."""
    lim = f"under {SEAM_WARN_DB:.0f} dB, {SEAM_BEAT_WARN_MS:.0f} ms"
    if kind != "hook":
        return item("loop_seam", "Loop", "ok", None, lim, "a straight cut: it doesn't loop back to its start")
    fix = _another_hook(rank)
    excess = abs(jump["excess_db"]) if jump else 0.0
    beat_read = beat_jump_ms is not None and beat_conf >= 1.5
    worst = "fail" if excess >= SEAM_FAIL_DB or (beat_read and beat_jump_ms >= SEAM_BEAT_FAIL_MS) else \
            "warn" if excess >= SEAM_WARN_DB or (beat_read and beat_jump_ms >= SEAM_BEAT_WARN_MS) else "ok"
    words = []
    if jump:
        words.append(f"the level {'jumps' if jump['seam_db'] >= 0 else 'drops'} {abs(jump['seam_db']):.1f} dB where it starts again "
                     f"({jump['excess_db']:+.1f} dB against its other downbeats)")
    if beat_read:
        words.append(f"the beat {'stays' if beat_jump_ms < SEAM_BEAT_WARN_MS else 'jumps'} within {beat_jump_ms:.0f} ms")
    elif beat_jump_ms is not None:
        words.append("the beat couldn't be read clearly at the seam")
    if worst == "ok":
        return item("loop_seam", "Loops cleanly", "ok", round(excess, 1), lim, "replays without a bump: " + "; ".join(words))
    return item("loop_seam", "The loop bumps", worst, round(excess, 1), lim, "; ".join(words), **fix)


def check_tab(tab):
    """tab: short.json's "tab" (None: no overlay)."""
    if not tab:
        return item("tab", "Tab", "ok", None, None, "no tab on screen")
    bars, ver = int(tab.get("bars") or 0), int(tab.get("verified") or 0)
    if bars and ver < bars:
        return item("tab", "The tab isn't all checked", "warn", f"{ver}/{bars}", f"{bars}/{bars}",
                    f"{bars - ver} of its {bars} bars aren't checked by ear in NOTES: the tab on screen may have wrong notes",
                    **_with({"tab": "off"}, "RENDER WITHOUT THE TAB",
                            "Check the bars in NOTES (VERIFIED), then render again; or render without the tab"))
    return item("tab", "Tab", "ok", f"{ver}/{bars}", None, f"every bar checked by ear, {tab.get('events', 0)} notes on screen")


# ---------------------------------------------------------------- measuring
def scan_video(path, cuts, shots_dir=None, rig_live=lambda: False, poll=2.0, size=SCAN_SIZE):
    """One decode of short.mp4 (idle priority, one thread, paused while the rig is live): per frame
    its black share and its difference from the frame before; one JPEG per shot (the middle of each
    cut) into shots_dir. -> {"frames", "black": bool array, "diff": float array (diff[0] = inf),
    "shots": [file names]}."""
    import numpy as np
    w, h = size
    fps = render.FPS
    mids = [int(((a + b) / 2) * fps) for a, b, _ in cuts]
    graph = f"[0:v:0]split=2[a][b];[a]scale={w}:{h}:flags=area,format=gray[g]"
    outs = ["-map", "[g]", "-f", "rawvideo", "pipe:1"]
    if shots_dir is not None and mids:
        Path(shots_dir).mkdir(parents=True, exist_ok=True)
        for old in Path(shots_dir).glob("shot-*.jpg"):
            old.unlink()
        sel = "+".join(f"eq(n,{m})" for m in mids)
        graph += f";[b]select='{sel}',scale={SHOT_SIZE[0]}:{SHOT_SIZE[1]}[s]"
        outs += ["-map", "[s]", "-fps_mode", "passthrough", "-q:v", "4", str(Path(shots_dir) / "shot-%02d.jpg")]
    else:
        graph += ";[b]nullsink"
    cmd = [*quiet(), "ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-filter_threads", "1", "-y", "-i", str(path),
           "-filter_complex", graph, *outs]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            start_new_session=True, env=_env())
    done = threading.Event()

    def pause():  # SIGSTOP while the rig is live, like render's encode
        paused = False
        while not done.wait(poll):
            live = rig_live()
            try:
                if live and not paused:
                    os.killpg(proc.pid, signal.SIGSTOP)
                    paused = True
                elif paused and not live:
                    os.killpg(proc.pid, signal.SIGCONT)
                    paused = False
            except OSError:
                return
    watcher = threading.Thread(target=pause, daemon=True)
    watcher.start()
    frame = w * h
    black, diff, prev = [], [], None
    try:
        while True:
            buf = proc.stdout.read(frame)
            if len(buf) < frame:
                break
            f = np.frombuffer(buf, np.uint8)
            black.append(float(np.count_nonzero(f < BLACK_LUMA)) / frame)
            diff.append(float("inf") if prev is None else float(np.mean(np.abs(f.astype(np.int16) - prev))))
            prev = f.astype(np.int16)
        err = proc.stderr.read().decode(errors="replace")
        proc.wait()
    finally:
        done.set()
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGCONT)
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
    if proc.returncode:
        raise QCError(f"couldn't decode short.mp4: {err.strip()[-200:]}")
    shots = sorted(p.name for p in Path(shots_dir).glob("shot-*.jpg")) if shots_dir is not None else []
    return {"frames": len(diff), "black": np.array(black) >= BLACK_SHARE, "diff": np.array(diff), "shots": shots}


def per_angle_spans(mask, cuts, fps=None, min_frames=1):
    """Runs of True frames, split at the cuts and named by the Angle on screen.
    -> {angle: [(Short time, seconds)]}."""
    fps = fps or render.FPS
    out = {}
    for a, b, name in cuts:
        i0, i1 = int(round(a * fps)), min(len(mask), int(round(b * fps)))
        for i, k in runs(mask[i0:i1], min_frames):
            out.setdefault(name, []).append(((i0 + i) / fps, k / fps))
    return out


def frozen_spans(diff, cuts, fps=None, min_s=FREEZE_WARN_S, black=None):
    """Frozen pictures per Angle: runs of frames that repeat the one before (diff under FREEZE_DIFF).
    A run of k repeats shows one picture for k + 1 frames. Each run stands alone: a 30 fps camera
    doubled to 60 repeats every other frame, two-frame runs that must not join up. Black frames
    (`black`) are the black check's, not a freeze. -> {angle: [(Short time, seconds)]} of the runs
    at least min_s long."""
    import numpy as np
    fps = fps or render.FPS
    same = np.asarray(diff) < FREEZE_DIFF
    if black is not None:
        same &= ~np.asarray(black, bool)
    out = {}
    for name, spans in per_angle_spans(same, cuts, fps, max(1, int(round(min_s * fps)) - 1)).items():
        out[name] = [(max(0.0, t - 1.0 / fps), s + 1.0 / fps) for t, s in spans]
    return out


def frame_times(path):
    """The video packets' timestamps (s, from the file's start), sorted; no decode. None if unreadable."""
    import numpy as np
    out = subprocess.run([*quiet(), "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=120, env=_env())
    try:
        t = np.array(sorted(float(x.strip().rstrip(",")) for x in out.stdout.split() if x.strip() and x.strip() != "N/A"))
    except ValueError:
        return None
    if len(t) < 3:
        return None
    try:
        start = render.probe(path)
        fmt_start = start["video"]["start"] if start["video"] else 0.0
    except render.RenderError:
        fmt_start = 0.0
    return t - t[0] + fmt_start  # relative, as render.probe's stream start counts


def frame_gaps(times, windows):
    """Holes in an Angle's frame timestamps inside windows [(file t0, file t1, Short time of t0)].
    -> ([(Short time, seconds, frames missing)], frames shown)."""
    import numpy as np
    dt = np.diff(times)
    step = float(np.median(dt)) if len(dt) else 0.0
    if step <= 0:
        return [], 0
    gaps, shown = [], 0
    for t0, t1, s0 in windows:
        inside = (times >= t0) & (times <= t1)
        shown += int(np.count_nonzero(inside))
        idx = np.flatnonzero(inside[:-1] & inside[1:]) if len(times) > 1 else []
        for i in idx:
            g = dt[i]
            if g > 1.5 * step:
                gaps.append((s0 + (times[i] - t0), round(float(g - step), 4), int(round(g / step)) - 1))
    return gaps, shown


def measure_balance(master, backing, rate=render.SR):
    """The guitar over the Backing in the master: the Backing (aligned by GCC within ±0.25 s, then
    fitted per channel by least squares) against what's left. -> (dB, lag s, confidence)."""
    import numpy as np
    m = np.asarray(master, np.float64)
    b = np.asarray(backing, np.float64)
    n = min(len(m), len(b))
    lag, conf = render.xcorr(m[:n].mean(axis=1)[:: rate // 16000], b[:n].mean(axis=1)[:: rate // 16000], 16000, 0.25)
    k = int(round(lag * rate))
    if k > 0:  # the Backing's content sits k samples later in the master
        b = np.vstack([np.zeros((k, b.shape[1])), b])[: len(m)]
    elif k < 0:
        b = b[-k:]
    n = min(len(m), len(b))
    m, b = m[:n], b[:n]
    fit = np.zeros_like(b)
    for c in range(m.shape[1]):
        den = float(np.dot(b[:, c], b[:, c]))
        fit[:, c] = b[:, c] * (float(np.dot(m[:, c], b[:, c])) / den if den else 0.0)
    rest = m - fit
    l_fit, _ = render.loudness(fit.astype(np.float32), rate=rate)
    l_rest, _ = render.loudness(rest.astype(np.float32), rate=rate)
    if not np.isfinite(l_fit) or not np.isfinite(l_rest):
        return None, lag, conf
    return l_rest - l_fit, lag, conf


def angle_drift(path, offset, refs, cuts, take_start, rate=render.SYNC_SR):
    """The Angle's sync measured again on each of its shots: its audio around the shot's middle
    against the reference it was synced to (lags within ±DRIFT_MAX_LAG_S).
    -> [(Short time, lag s, confidence)]."""
    import numpy as np
    p = render.probe(path)
    if not p["audio"]:
        return []
    sig = render.decode(path, 0, None, 1, rate)[:, 0]
    a0 = p["audio"]["start"]
    out = []
    for a, b, name in cuts:
        mid = (a + b) / 2
        w = min(DRIFT_WINDOW_S, max(2.0, b - a))
        t0 = take_start + mid - w / 2  # Take time
        i_ref = int(round(t0 * rate))
        i_sig = int(round((t0 - offset - a0) * rate))
        n = int(w * rate)
        if i_ref < 0 or i_sig < 0:
            continue
        best = None
        for ref in refs:
            r, s = ref[i_ref: i_ref + n], sig[i_sig: i_sig + n]
            if len(r) < n // 2 or len(s) < n // 2 or not np.any(r) or not np.any(s):
                continue
            lag, conf = render.xcorr(s, r, rate, DRIFT_MAX_LAG_S)
            if best is None or conf > best[2]:
                best = (round(mid, 2), round(lag, 4), round(conf, 1))
        if best:
            out.append(best)
    return out


# ---------------------------------------------------------------- the whole check
def _cuts(report):
    return [(float(c["start"]), float(c["end"]), c["angle"]) for c in report.get("cuts") or []]


def _src(report):
    """Each cut's Section time at its start (the hook cut's shots aren't where they play, D101)."""
    return [float(c.get("src", c["start"])) for c in report.get("cuts") or []]


def _segments(report, dur):
    segs = (report.get("cut") or {}).get("segments")
    return [{k: float(x[k]) for k in ("out", "src", "len")} for x in segs] if segs else [{"out": 0.0, "src": 0.0, "len": dur}]


def first_loud(x, rate=render.SR, rel_db=HOOK_REL_DB, block_s=0.01):
    """When x first comes within rel_db of its loud level (the 95th percentile of 10 ms RMS, the louder
    channel). -> s, or None (silent)."""
    import numpy as np
    x = np.asarray(x, np.float64)
    x = x[:, None] if x.ndim == 1 else x
    hop = max(1, int(rate * block_s))
    n = len(x) // hop
    if not n:
        return None
    rms = np.sqrt((x[: n * hop].reshape(n, hop, -1) ** 2).mean(axis=1)).max(axis=1)
    loud_ = float(np.percentile(rms, 95))
    if loud_ <= 1e-7:
        return None
    hit = np.flatnonzero(rms >= loud_ * 10 ** (rel_db / 20))
    return round(float(hit[0]) * block_s, 3) if len(hit) else None


def _section_seconds(info, report):
    if (report.get("cut") or {}).get("kind") == "hook":  # the hook cut's planned length (D101)
        return report.get("duration")
    s = info.get("section") or {}
    try:
        return round(float(s["end"]) - float(s.get("first_note", s["cue"])), 3)
    except (KeyError, TypeError, ValueError):
        return report.get("duration")


def _safe(checks, fn, cid, label):
    """A check that couldn't measure becomes a warning, never a crash of the whole verdict."""
    try:
        r = fn()
        checks.extend(r if isinstance(r, list) else [r])
    except Exception as e:  # noqa: BLE001
        checks.append(item(cid, label, "warn", None, None, f"couldn't measure: {str(e)[-160:]}", ""))


def check(take_dir, progress=lambda f, note="": None, rig_live=studio.rig_live, poll=5.0):
    """Check the Take's rendered Short; write <take>/qc.json. -> the verdict."""
    import numpy as np
    t_start, cpu0 = time.monotonic(), os.times()
    d = render._take_dir(take_dir)
    short = d / "short.mp4"
    try:
        report = json.loads((d / "short.json").read_text())
    except (OSError, ValueError):
        report = None
    if not short.is_file() or report is None:
        raise QCError("no Short to check (render it first)")
    info = render._info(d)
    while rig_live():
        progress(0.0, "paused: the rig is live")
        time.sleep(poll)
    cuts = _cuts(report)
    srcs = _src(report)
    tl = report.get("timeline") or {}
    take_start, dur = float(tl.get("take_start", 0.0)), float(report.get("duration") or 0.0)
    kind = (report.get("cut") or {}).get("kind", "plain")
    rank = (report.get("options") or {}).get("hook_rank", 0)
    segs = _segments(report, dur)
    lo = min(x["src"] for x in segs)
    span = max(x["src"] + x["len"] for x in segs) - lo
    angles = report.get("angles") or {}
    shown = {n: sum(b - a for a, b, m in cuts if m == n) for n in angles}
    usable = [n for n, a in angles.items() if a.get("used")]
    others = {n: len([m for m in usable if m != n]) for n in angles}
    audio = render.audio_files(d, info.get("audio"))
    checks = []

    progress(0.05, "checking the format")
    p = render.probe(short)
    checks.append(check_format(p, codec=(report.get("encoder") or {}).get("codec", "h264")))
    checks.append(check_duration(p["duration"] if p["duration"] else None, _section_seconds(info, report)))
    if kind == "hook" and checks[-1]["level"] == "ok":
        checks[-1]["detail"] = f"{checks[-1]['value']:.1f} s: the hook, then the Section to a downbeat"

    progress(0.1, "checking the sound")
    lufs = tp = None

    def loud():
        nonlocal lufs, tp
        lufs, tp = render.loudness(path=short)
        return [check_loudness(lufs), check_true_peak(tp)]
    _safe(checks, loud, "loudness", "Loudness")
    mix = None
    try:
        mix = render.decode(short, 0, None, 2)
    except render.RenderError:
        pass
    di = di_out = None
    pre = min(0.3, take_start + lo)
    if audio["di"]:
        try:
            di = render.decode(audio["di"], max(0.0, take_start + lo - 0.3), span + 0.6, 1)[:, 0]
        except render.RenderError:
            di = None

    def out_time(x, at0):
        """A Section-time recording (sample 0 = Section time at0) as the Short plays it, segment by segment."""
        parts = []
        for sg in segs:
            i = int(round((sg["src"] - at0) * render.SR))
            parts.append(x[max(0, i): max(0, i) + int(round(sg["len"] * render.SR))])
        return np.concatenate(parts) if parts else x[:0]
    if di is not None:
        di_out = out_time(di, lo - pre)

    def clipping():
        hot = int(np.count_nonzero(np.abs(mix) >= 0.999)) if mix is not None else 0
        ev = clip_events(di_out) if di_out is not None else None
        return check_clipping(ev, hot)
    _safe(checks, clipping, "clipping", "Clipping")

    def silence():
        gaps = silent_spans(mix) if mix is not None else []
        cuts_by = {}
        if audio["rig"]:
            cuts_by["Rig Print"] = dropouts(out_time(render.decode(audio["rig"], take_start + lo, span, 2), lo))
        if di_out is not None:
            cuts_by["DI"] = dropouts(di_out)
        return check_silence(gaps, cuts_by)
    _safe(checks, silence, "silence", "Gaps")

    def edges():
        if kind == "hook":
            return item("edges", "Start and end", "ok", None, None,
                        "opens on the hook and ends on a downbeat that loops into it (the loop check below)")
        if di is None:
            return check_edges(None, None, None)
        hop = int(0.05 * render.SR)
        body = di[int(pre * render.SR): int((pre + dur) * render.SR)].astype(np.float64)
        nb = len(body) // hop
        if nb < 4:
            return check_edges(None, None, None)
        env = np.sqrt((body[: nb * hop].reshape(nb, hop) ** 2).mean(axis=1))
        loud_ = float(np.percentile(env, 95)) + 1e-12
        rel = lambda x: 20 * np.log10(np.sqrt(np.mean(np.asarray(x, np.float64) ** 2)) / loud_ + 1e-12) if len(x) else None  # noqa: E731
        tail = rel(body[-int(EDGE_TAIL_S * render.SR):])
        after = rel(di[int((pre + dur) * render.SR): int((pre + dur + EDGE_TAIL_S) * render.SR)])
        head = rel(di[max(0, int((pre - 0.15) * render.SR)): int(pre * render.SR)]) if pre >= 0.15 else None
        return check_edges(tail, after, head)
    _safe(checks, edges, "edges", "Start and end")

    progress(0.2, "checking the balance")

    def balance():
        a = report.get("audio") or {}
        intent = a.get("guitar_vs_backing_db")
        backing = a.get("backing")
        wav = d / "preview.wav"
        if not backing or not Path(backing).is_file() or not wav.is_file():
            return check_balance(None, intent, "no Backing or preview.wav")
        master = render.decode(wav, 0, None, 2)
        try:  # where render cut the Backing (D60); the fit finds it within ±0.25 s anyway
            lag0 = studio.stem_lag(tl["song_id"]) if tl.get("song_id") else 0.0
        except (KeyError, OSError, ValueError, studio.StudioError, subprocess.SubprocessError):
            lag0 = 0.0
        bk = render.decode(backing, float(tl.get("song_start", 0.0)) + lag0, len(master) / render.SR, 2)
        measured, lag, conf = measure_balance(master, bk)
        if conf < render.SYNC_MIN_CONF:
            return item("balance", "The song doesn't line up", "fail", round(conf, 1), f"{render.SYNC_MIN_CONF:.0f}σ",
                        "the Backing couldn't be found in the master", "Render it again", "render")
        if abs(lag) > 0.02:
            return item("balance", "The song is out of time", "fail", round(1000 * lag, 1), "20 ms",
                        f"the Backing sits {1000 * lag:+.0f} ms off in the master", "Render it again", "render")
        return check_balance(measured, intent, a.get("ratio_source", ""))
    _safe(checks, balance, "balance", "Guitar balance")

    progress(0.25, "checking the hook")
    heard = first_loud(di_out, rel_db=GUITAR_REL_DB) if di_out is not None else None
    _safe(checks, lambda: check_hook_sound(first_loud(mix) if mix is not None else None, kind, rank), "hook_sound", "The start")
    close = [a for a, b, n in cuts if (angles.get(n) or {}).get("role") in ("fretboard", "picking")]
    has_close = any(a.get("used") and a.get("role") in ("fretboard", "picking") for a in angles.values())
    if di_out is None:
        checks.append(item("hook_guitar", "Guitar from the start", "ok", None, f"by {HOOK_GUITAR_S:.0f} s", "no DI to check it"))
    else:
        _safe(checks, lambda: check_hook_guitar(heard, min(close) if close else None, has_close, kind, rank),
              "hook_guitar", "Guitar from the start")

    def count_in():
        if mix is None or heard is None:
            return check_count_in([], kind, rank)
        mono = mix.mean(axis=1)
        return check_count_in(count_in_clicks(render.onsets(mono), heard, mono), kind, rank)
    _safe(checks, count_in, "count_in", "Count-in")

    def seam():
        if kind != "hook" or mix is None:
            return check_loop_seam(None, None, kind, rank)
        grid = (report.get("cut") or {}).get("grid") or []
        bar = float(np.median(np.diff(grid))) if len(grid) > 2 else 0.0
        if bar <= 0 and (info.get("section") or {}).get("bpm"):
            bar = 240.0 / float(info["section"]["bpm"])
        jump_ms, conf = seam_beat_jump_ms(mix, render.SR, bar / 4) if bar > 0 else (None, 0.0)
        jump = render.loop_jump(mix, render.out_downbeats(segs, grid), bar / 4 if bar > 0 else 0.25)
        return check_loop_seam(jump, jump_ms, kind, rank, conf)
    _safe(checks, seam, "loop_seam", "Loop")
    checks.append(check_tab(report.get("tab")))

    unused = {n: a.get("reason") or ("its sound didn't match the Take, and its recorder's clock put it outside the Short"
                                     if a.get("method") == "clock" else "no phrase picked it")
              for n, a in angles.items() if not shown.get(n)}
    if unused:
        checks.append(item("angles", "Camera" + ("s" if len(unused) > 1 else "") + " left out", "warn", len(unused), None,
                           "; ".join(f"{n.title()}: {r}" for n, r in unused.items()), "", angle_names=sorted(unused)))
    elif angles:
        checks.append(item("angles", "Cameras", "ok", len(angles), None, f"all {len(angles)} shown"))

    progress(0.3, "checking the cameras' sync")
    refs = {}
    for part in ("record", "rig", "di"):
        if audio[part]:
            try:
                x = render.decode(audio[part], 0, None, 1, render.SYNC_SR)[:, 0]
                refs[part] = x / (np.max(np.abs(x)) + 1e-9)
            except render.RenderError:
                pass
    for name, a in angles.items():
        if not shown.get(name):
            continue
        fname = (info.get("angles") or {}).get(name)
        path = d / fname if fname else None
        mine = [c for c in cuts if c[2] == name]
        mine_src = [(src, src + (b - a), n, a) for (a, b, n), src in zip(cuts, srcs) if n == name]

        def sync(name=name, a=a, path=path, mine=mine, mine_src=mine_src):
            drifts = []
            if mine and path and path.is_file() and a.get("method") == "audio" and refs:
                ref = [refs[a["ref"]]] if a.get("ref") in refs else list(refs.values())
                drifts = angle_drift(path, float(a["offset"]), ref, [c[:3] for c in mine_src], take_start)
                back = lambda t: next((t - s0 + u0 for s0, s1, _, u0 in mine_src if s0 - 1e-6 <= t <= s1 + 1e-6), t)  # noqa: E731
                drifts = [(round(back(t), 2), lag, conf) for t, lag, conf in drifts]
            return check_sync(name, a, shown.get(name, 0.0), drifts, others.get(name, 0))
        _safe(checks, sync, f"sync:{name}", f"{name.title()} camera sync")

        def dropped(name=name, a=a, path=path, mine=mine, mine_src=mine_src):
            if not mine or not path or not path.is_file():
                return check_dropped(name, None, 0, shown.get(name, 0.0), others.get(name, 0))
            times = frame_times(path)
            if times is None:
                return check_dropped(name, None, 0, shown.get(name, 0.0), others.get(name, 0))
            off = float(a.get("offset", 0.0))
            windows = [(take_start + s0 - off, take_start + s1 - off, u0) for s0, s1, _, u0 in mine_src]
            gaps, n = frame_gaps(times, windows)
            return check_dropped(name, gaps, n, shown.get(name, 0.0), others.get(name, 0))
        _safe(checks, dropped, f"dropped:{name}", f"{name.title()} camera frames")

    progress(0.4, "watching the picture")
    scan = None
    try:
        scan = scan_video(short, cuts, d / "qc", rig_live=rig_live, poll=min(poll, 2.0))
    except (QCError, OSError) as e:
        checks.append(item("picture", "Picture unreadable", "fail", None, None, str(e)[-200:], "Render it again", "render"))
    if scan is not None:
        blacks = per_angle_spans(scan["black"], cuts)
        frozen = frozen_spans(scan["diff"], cuts, black=scan["black"])
        for name in [n for n in angles if shown.get(n)]:
            checks.append(check_frozen(name, frozen.get(name, []), shown.get(name, 0.0), others.get(name, 0)))
            checks.append(check_black(name, blacks.get(name, []), shown.get(name, 0.0), others.get(name, 0)))
    progress(0.95, "writing the verdict")
    cpu1 = os.times()
    cost = {"wall_s": round(time.monotonic() - t_start, 2),
            "cpu_s": round((cpu1.user - cpu0.user) + (cpu1.system - cpu0.system)
                           + (cpu1.children_user - cpu0.children_user) + (cpu1.children_system - cpu0.children_system), 2)}
    shots = []
    for i, (a, b, name) in enumerate(cuts):
        f = f"qc/shot-{i + 1:02d}.jpg"
        shots.append({"start": a, "end": b, "angle": name, "frame": f if (d / f).is_file() else ""})
    out = verdict(checks, take=str(d), short=str(short), rendered=report.get("rendered", ""),
                  checked=time.strftime("%Y-%m-%d %H:%M:%S"), seconds=report.get("duration"),
                  shots=shots, cost=cost, measured={"lufs": lufs, "true_peak": tp})
    write(d, out)
    progress(1.0, "")
    return out


def write(take_dir, data):
    path = Path(take_dir) / "qc.json"
    tmp = path.with_name(".qc.json.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=float) + "\n")
    tmp.replace(path)
    return path


def failed(take_dir, error, rendered=""):
    """The checking itself couldn't run: the verdict says so (not ok: nothing unchecked looks ready)."""
    c = item("qc", "The Short couldn't be checked", "fail", None, None, str(error)[-300:],
             "Check it again (CHECK), or render it again", "render")
    return write(take_dir, verdict([c], take=str(take_dir), rendered=rendered, checked=time.strftime("%Y-%m-%d %H:%M:%S")))


def load(take_dir):
    """The saved verdict, with "stale": true when the Short was rendered again after it (or under
    an older RULE). None when there's none."""
    d = Path(take_dir)
    try:
        q = json.loads((d / "qc.json").read_text())
    except (OSError, ValueError):
        return None
    try:
        rendered = json.loads((d / "short.json").read_text()).get("rendered", "")
    except (OSError, ValueError):
        rendered = ""
    q["stale"] = bool(q.get("rule") != RULE or (rendered and q.get("rendered") and q["rendered"] != rendered))
    return q


def summary(q):
    """One line for a notification or the phone: "ready" / "2 problems: ...". """
    if not q:
        return "not checked"
    if q.get("ok"):
        w = q.get("warnings") or []
        return "ready" + (f" ({len(w)} to look at)" if w else "")
    p = q.get("problems") or []
    return f"{len(p)} problem{'s' if len(p) != 1 else ''}: " + "; ".join(p)


# ---------------------------------------------------------------- shell
def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    try:
        if cmd == "check" and len(argv) == 3:
            q = check(argv[2], progress=lambda f, note="": print(f"\r{round(100 * f):3d} % {note:30s}", end="", flush=True))
            print()
        elif cmd == "show" and len(argv) == 3:
            q = load(argv[2])
            if q is None:
                print("qc: not checked yet", file=sys.stderr)
                return 1
        else:
            print(__doc__.split("\n\n")[-1])
            return 2
    except (QCError, render.RenderError) as e:
        print(f"qc: {e}", file=sys.stderr)
        return 1
    print(f"{'OK' if q['ok'] else 'NOT OK'}: {summary(q)}")
    for c in q["checks"]:
        mark = {"ok": " ", "warn": "!", "fail": "X"}.get(c["level"], "?")
        print(f" {mark} {c['label']}: {c['detail']}" + (f"  -> {c['fix']}" if c["level"] != "ok" and c.get("fix") else ""))
    if q.get("cost"):
        print(f"cost: {q['cost']['wall_s']} s wall, {q['cost']['cpu_s']} s CPU")
    return 0 if q["ok"] else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
