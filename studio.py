# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Studio: the songs the Shorts are made from, their Backings, and their Sections (GuitarMood's
STUDIO view drives all of it; this is also its shell).

A song is an audio file in RECORDS (~/Projects/shorts/records, SHORTS_RECORDS overrides); its id
is the file's stem. Adding one copies it there under a slug of its name and queues its Backing.

A Backing is the song with parts removed, made with Demucs (htdemucs_6s: drums, bass, guitar,
piano, vocals, other) and kept as RECORDS/backing/<id>.<kind>.flac:
  no-guitar             what Practice plays when the Section's Backing removes the guitar
  no-guitar-no-vocals   ... the guitar and the vocals
The guitar, drums and vocals stems stay in RECORDS/stems/<id>/ for finding Sections.

Demucs keeps every CPU thread busy for about five minutes a song, so the Backing queue never runs
while the rig plays (experiments D57): a job waits while Qtractor runs, and a running one is paused
(SIGSTOP) the moment Qtractor starts and continued when it stops. The queue is a folder of job
files beside section.json (backing-queue/<id>.json); one worker at a time (a lock) works through
it, detached from GuitarMood (systemd-run), and a desktop notification says when a Backing is ready.
A job has a "kind": "backing" (the default, and every job file older than the kind) or "render"
(render.py: a kept Take becomes its Short, experiments D58), which waits for the rig the same way.
The worker runs with numpy and librosa (this file's script header) because a render needs them.

A Section is saved into practice.py's library (sections/<id>.json) with its "first_note", its
Backing ("backing_record" and "backing": {"remove": [...]}) and its cue: a run-in of two bars before
the first note (four seconds when the tempo isn't known).

  uv run studio.py songs                      the songs, their Backings and queue state
  uv run studio.py add FILE                   copy a song in and queue its Backing
  uv run studio.py queue ID                   queue (again) a song's Backing
  uv run studio.py worker                     work through the queue (what GuitarMood starts)
  uv run studio.py adopt ID DIR               take Demucs stems already made (DIR/<stem>.wav|flac)
"""

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice  # noqa: E402

REPO = Path(__file__).resolve().parent
RECORDS = Path(os.environ.get("SHORTS_RECORDS", "~/Projects/shorts/records")).expanduser()
AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".aiff"}
STEMS = ("drums", "bass", "other", "vocals", "guitar", "piano")  # htdemucs_6s
KEEP_STEMS = ("guitar", "drums", "vocals")  # for finding Sections
BACKINGS = {  # what a Section's Backing removes -> the file kind and the stems it's made of
    "guitar": ("no-guitar", ("drums", "bass", "other", "vocals", "piano")),
    "guitar+vocals": ("no-guitar-no-vocals", ("drums", "bass", "other", "piano")),
}
RUN_IN_BARS, RUN_IN_DEFAULT_S = 2, 4.0
DEMUCS = ["uv", "run", "--quiet", "--python", "3.12", "--with", "torch==2.5.1", "--with", "torchaudio==2.5.1",
          "--with", "demucs", "--with", "numpy<2", "--extra-index-url", "https://download.pytorch.org/whl/cpu",
          "--index-strategy", "unsafe-best-match", "-m", "demucs", "-n", "htdemucs_6s", "--float32", "--clip-mode", "none"]


class StudioError(Exception):
    pass


def shorts_dir():
    return practice.SECTION.parent


def queue_dir():
    return shorts_dir() / "backing-queue"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "song"


def fmt(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


# ---------------------------------------------------------------- songs
_META = {}


def meta(path):
    """-> {"title", "artist", "album", "duration"} from the file's tags (ffprobe), cached per file version."""
    path = Path(path)
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _META:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=title,artist,album",
                              "-of", "json", str(path)], capture_output=True, text=True, timeout=30)
        try:
            fmt_ = json.loads(out.stdout)["format"]
        except (ValueError, KeyError):
            raise StudioError(f"not an audio file ffprobe can read: {path.name}") from None
        tags = {k.lower(): v for k, v in (fmt_.get("tags") or {}).items()}
        _META[key] = {"title": tags.get("title") or path.stem, "artist": tags.get("artist", ""),
                      "album": tags.get("album", ""), "duration": round(float(fmt_.get("duration") or 0), 2)}
    return _META[key]


def backing_path(song_id, remove):
    return RECORDS / "backing" / f"{song_id}.{BACKINGS[remove][0]}.flac"


def stems_dir(song_id):
    return RECORDS / "stems" / song_id


def record_path(song_id):
    for f in sorted(RECORDS.glob(f"{glob_escape(song_id)}.*")):
        if f.suffix.lower() in AUDIO and f.is_file():
            return f
    raise StudioError(f"no song {song_id!r} in {RECORDS}")


LAG_SR = 44100


def _decode_mono(path, start, dur):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", str(start), "-t", str(dur), "-i", str(path),
                          "-ac", "1", "-ar", str(LAG_SR), "-f", "f32le", "-"], capture_output=True, check=True, timeout=120).stdout
    return np.frombuffer(raw, dtype=np.float32)


def stem_lag(song_id):
    """How late (s) the song's stems and Backings run against the song as ffmpeg and mpv decode it.
    Demucs keeps an mp3's encoder delay (1105 samples, 25.06 ms at 44.1 kHz, experiments D60), so a
    time read off a stem is song time + this, and a Backing is cut at song time + this. Measured
    once (GCC-PHAT, the song against its drum stem or Backing over 30 s) and kept in the stems
    folder; 0.0 when the song has no stems."""
    import numpy as np
    d = stems_dir(song_id)
    rec = record_path(song_id)
    other = next((f for f in (d / "drums.flac", d / "guitar.flac", *sorted((RECORDS / "backing").glob(f"{glob_escape(song_id)}.*.flac")))
                  if f.is_file()), None)
    if other is None:
        return 0.0
    cache = d / "timeline.json"
    st = rec.stat()
    stamp = [st.st_size, st.st_mtime_ns, other.stat().st_mtime_ns]
    try:
        c = json.loads(cache.read_text())
        if c.get("stamp") == stamp:
            return float(c["lag_s"])
    except (OSError, ValueError, KeyError):
        pass
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(rec)],
                               capture_output=True, text=True, timeout=30).stdout.strip() or 0)
    start = max(0.0, dur / 2 - 15)
    a, b = _decode_mono(rec, start, 30), _decode_mono(other, start, 30)
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    r = np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n))
    cc = np.fft.irfft(r / (np.abs(r) + 1e-12), n)
    m = int(0.3 * LAG_SR)
    cc = np.concatenate([cc[-m:], cc[:m + 1]])
    lag = round((int(np.argmax(np.abs(cc))) - m) / LAG_SR, 5)
    try:
        d.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"lag_s": lag, "stamp": stamp, "against": other.name}))
    except OSError:
        pass
    return lag


def glob_escape(s):
    return re.sub(r"([*?\[])", r"[\1]", s)


def song(song_id):
    f = record_path(song_id)
    try:
        m = meta(f)
    except (OSError, StudioError, subprocess.TimeoutExpired):
        m = {"title": f.stem, "artist": "", "album": "", "duration": 0}
    return {"id": song_id, "record": str(f), **m,
            "backings": {r: str(backing_path(song_id, r)) if backing_path(song_id, r).is_file() else None for r in BACKINGS},
            "stems": str(stems_dir(song_id)) if stems_dir(song_id).is_dir() else None,
            "job": job(song_id)}


def songs():
    """Every song in RECORDS, by title."""
    if not RECORDS.is_dir():
        return []
    out = [song(f.stem) for f in RECORDS.iterdir() if f.is_file() and f.suffix.lower() in AUDIO]
    return sorted(out, key=lambda s: s["title"].lower())


def add_song(src, queue=True, spawn=None):
    """Copy an audio file into RECORDS (named by its title tag, else its name) and queue its Backing.
    The same file added again is the same song. -> the song."""
    src = Path(src).expanduser()
    if not src.is_file() or src.suffix.lower() not in AUDIO:
        raise StudioError(f"not an audio file: {src}")
    m = meta(src)
    song_id = slug(m["title"] if m["title"] != src.stem else src.stem)
    RECORDS.mkdir(parents=True, exist_ok=True)
    dest = RECORDS / f"{song_id}{src.suffix.lower()}"
    n = 2
    while dest.exists() and dest.stat().st_size != src.stat().st_size:  # a different song with the same name
        song_id = f"{slug(m['title'])}-{n}"
        dest, n = RECORDS / f"{song_id}{src.suffix.lower()}", n + 1
    if not dest.exists():
        tmp = dest.with_name(f".{dest.name}.part")
        shutil.copyfile(src, tmp)
        tmp.replace(dest)
    if queue and not all(backing_path(song_id, r).is_file() for r in BACKINGS):
        queue_backing(song_id, spawn=spawn)
    return song(song_id)


# ---------------------------------------------------------------- the Backing queue
ACTIVE = ("waiting", "running", "paused")


def job(song_id):
    """A queued job by id (a Backing's is its song id). -> the job, with its "kind", or None."""
    try:
        j = json.loads((queue_dir() / f"{song_id}.json").read_text())
    except (OSError, ValueError):
        return None
    j.setdefault("kind", "backing")  # job files from before the queue had kinds
    if j.get("state") in ("running", "paused") and not worker_alive():
        j["state"] = "waiting"  # its worker died: the next worker takes it from the start
    return j


def jobs():
    d = queue_dir()
    out = [job(f.stem) for f in sorted(d.glob("*.json"))] if d.is_dir() else []
    return sorted([j for j in out if j], key=lambda j: j.get("queued", 0))


def _write_job(song_id, **fields):
    path = queue_dir() / f"{song_id}.json"
    try:
        j = json.loads(path.read_text())
    except (OSError, ValueError):
        j = {}
    j.update(fields, updated=time.time())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(j, indent=1))
    tmp.replace(path)
    return j


def queue_job(job_id, kind="backing", spawn=None, **fields):
    """Queue a job of a kind (again: a failed or finished one starts over; a waiting or running one
    stays as it is) and make sure a worker is on it. -> the job."""
    j = job(job_id)
    if not (j and j.get("state") in ACTIVE):
        (queue_dir() / f"{job_id}.json").unlink(missing_ok=True)
        j = _write_job(job_id, id=job_id, kind=kind, **fields, queued=time.time(), state="waiting",
                       progress=0.0, error="", note="")
    ensure_worker(spawn)
    return j


def queue_backing(song_id, spawn=None):
    """Queue a song's Backing (again: a failed or finished one starts over) and make sure a worker
    is on it. -> the job."""
    return queue_job(song_id, "backing", spawn, record=str(record_path(song_id)))


def cancel_backing(song_id):
    """Drop a song from the queue. A running Demucs for it stops (the worker sees the job gone)."""
    (queue_dir() / f"{song_id}.json").unlink(missing_ok=True)


def _lock_path():
    return queue_dir() / ".worker.lock"


def worker_alive():
    path = _lock_path()
    if not path.exists():
        return False
    with path.open("a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(fh, fcntl.LOCK_UN)
        return False


def ensure_worker(spawn=None):
    """Start a detached worker unless one is running. SHORTS_NO_WORKER=1 never starts one (tests)."""
    if os.environ.get("SHORTS_NO_WORKER") or worker_alive():
        return False
    (spawn or _spawn_worker)()
    return True


def _spawn_worker():
    uv = shutil.which("uv") or "uv"
    cmd = [uv, "run", "--quiet", str(REPO / "studio.py"), "worker"]
    env = {k: os.environ[k] for k in ("PATH", "SHORTS_SECTION", "SHORTS_RECORDS", "HOME", "XDG_CACHE_HOME") if k in os.environ}
    if shutil.which("systemd-run"):  # its own unit: it outlives GuitarMood and the terminal
        r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit=shorts-backing-{int(time.time())}",
                            f"--working-directory={REPO}", *[f"--setenv={k}={v}" for k, v in env.items()],
                            "--nice=19", "-p", "IOSchedulingClass=idle", "--", *cmd],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return
    subprocess.Popen(cmd, cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def _wake_path():
    return queue_dir() / ".wake"


def wake():
    """GuitarMood's "done for today" (D104): the rig just closed, so a worker waiting for it looks now
    instead of at its next poll."""
    path = _wake_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{time.time()}\n")


def _wake_stamp():
    try:
        return _wake_path().stat().st_mtime_ns
    except OSError:
        return None


def nap(seconds, step=0.25):
    """Sleep up to `seconds`, cut short by wake(). -> True if woken."""
    start, end = _wake_stamp(), time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(min(step, max(0.0, end - time.monotonic())))
        if _wake_stamp() != start:
            return True
    return False


def rig_live():
    """The rig runs (Qtractor or rigd, whichever hosts it: rig_host.py): it may be playing, so Demucs waits."""
    return subprocess.run(["pgrep", "-x", "qtractor|rigd"], capture_output=True).returncode == 0


def notify(title, body=""):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "GuitarMood", title, body], capture_output=True)


def worker(rig_live=rig_live, separate=None, poll=5.0, notify=notify, once=False):
    """Work through the queue, oldest first, one job at a time, never while the rig is live: a
    "backing" job runs Demucs (`separate`), a "render" job render.py. Returns when the queue is
    empty (or another worker holds the lock)."""
    separate = separate or demucs
    queue_dir().mkdir(parents=True, exist_ok=True)
    with _lock_path().open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return "another worker is running"
        done = []
        while True:
            waiting = [j for j in jobs() if j["state"] == "waiting"]
            if not waiting:
                return f"queue empty ({len(done)} done)"
            j = waiting[0]
            sid = j["id"]
            if rig_live():
                _write_job(sid, state="waiting", note="waits for the rig to close")
                nap(poll)  # GuitarMood's "done for today" wakes it at once (D104)
                continue
            _write_job(sid, state="running", progress=0.0, note="", error="", started=time.time())
            kind = j.get("kind", "backing")
            try:
                if kind == "render":
                    made = _render_job(j, rig_live=rig_live, poll=poll)
                else:
                    made = make_backing(sid, separate=separate, rig_live=rig_live, poll=poll)
            except Cancelled:
                continue
            except Exception as e:  # noqa: BLE001 - a job fails, the queue goes on
                _write_job(sid, state="failed", error=str(e)[-400:])
                what = "The Short" if kind == "render" else "Backing"
                notify(f"{what} failed", f"{j.get('name') or sid}: {str(e)[-200:]}")
            else:
                if (queue_dir() / f"{sid}.json").exists():
                    _write_job(sid, state="done", progress=1.0, note="", finished=time.time(), made=made)
                    if kind == "render":
                        warn = "; ".join(made.get("warnings") or [])
                        q = made.get("qc") or {}
                        verdict = ("" if not q else " · QC: ready" if q.get("ok")
                                   else " · QC: " + "; ".join(q.get("problems") or ["not ok"])[:200])
                        notify("Short ready" if q.get("ok", True) else "Short ready: check it before uploading",
                               f"{j.get('name') or sid}: {made['short']}{verdict}" + (f" ({warn[:200]})" if warn else ""))
                    else:
                        title = song(sid)["title"]
                        notify("Backing ready", f"{title}: practice it with the guitar removed (GuitarMood ▶ SHORTS)")
                    done.append(sid)
            if once:
                return f"{len(done)} done"


class Cancelled(Exception):
    pass


def _render_job(j, rig_live=rig_live, poll=5.0):
    """A "render" job: render.py makes the Take's short.mp4 (its encode pauses while the rig is live)."""
    import render
    report = render.render(j["take"], progress=lambda p, note="": _progress(j["id"], p, note),
                           rig_live=rig_live, poll=poll)
    return {"short": report["short"], "report": report["report"], "warnings": report["warnings"], "qc": report.get("qc")}


def make_backing(song_id, separate, rig_live=rig_live, poll=5.0):
    """Demucs the song into a work folder, keep the stems worth keeping, mix the Backings. -> paths."""
    record = record_path(song_id)
    work = queue_dir() / f"{song_id}.work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        stems = separate(record, work, lambda p, note="": _progress(song_id, p, note), rig_live, poll)
        return adopt(song_id, stems)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _progress(song_id, fraction, note=""):
    if not (queue_dir() / f"{song_id}.json").exists():
        raise Cancelled(song_id)
    _write_job(song_id, progress=round(fraction, 3), note=note,
               state="paused" if note.startswith("paused") else "running")


def demucs(record, work, progress, rig_live=rig_live, poll=5.0):
    """Run Demucs (nice 19, idle I/O) on the record; SIGSTOP it while the rig is live, SIGCONT after.
    -> {stem: path}."""
    cmd = ["nice", "-n", "19", "ionice", "-c3", *DEMUCS, "-o", str(work), str(record)]
    log = (work / "demucs.log").open("w+b")
    try:
        proc = pausable(cmd, log, work, lambda paused: progress(_demucs_fraction(work / "demucs.log"),
                                                                "paused: the rig is live" if paused else ""),
                        rig_live=rig_live, poll=poll)
    finally:
        log.close()
    if proc.returncode:
        tail = (work / "demucs.log").read_bytes()[-600:].decode(errors="replace")
        raise StudioError(f"Demucs failed ({proc.returncode}): {tail.splitlines()[-1] if tail else ''}")
    out = work / "htdemucs_6s" / record.stem
    return {s: out / f"{s}.wav" for s in STEMS}


def pausable(cmd, log, cwd, tick, rig_live=rig_live, poll=5.0):
    """Run cmd in its own process group (output to the open file `log`), SIGSTOP the group while the
    rig is live and SIGCONT it after; tick(paused) every poll (it may raise to stop the job: the
    group is terminated). -> the finished Popen."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    paused = False
    try:
        while proc.poll() is None:
            if paused:
                nap(min(poll, 2.0))  # a frozen job continues as soon as "done for today" says the rig closed (D104)
            else:
                try:  # a running job's end is seen at once, not at the next check (D104)
                    proc.wait(min(poll, 2.0))
                    break
                except subprocess.TimeoutExpired:
                    pass
            live = rig_live()
            if live and not paused:
                os.killpg(proc.pid, signal.SIGSTOP)
                paused = True
            elif paused and not live:
                os.killpg(proc.pid, signal.SIGCONT)
                paused = False
            tick(paused)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGCONT)
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        proc.wait(10)
        raise
    return proc


def _demucs_fraction(log):
    try:
        tail = log.read_bytes()[-2000:].decode(errors="replace")
    except OSError:
        return 0.0
    m = re.findall(r"([\d.]+)/([\d.]+) \[", tail)
    if not m:
        return 0.0
    done, total = (float(x) for x in m[-1])
    return min(0.99, done / total) if total else 0.0


def adopt(song_id, stems):
    """Stems already separated ({stem: path}, all six) -> the Backings (FLAC) and the kept stems.
    -> {"backings": {...}, "stems": dir}."""
    missing = [s for s in STEMS if not Path(stems.get(s, "")).is_file()]
    if missing:
        raise StudioError(f"Demucs left no {', '.join(missing)} stem")
    made = {}
    for remove, (kind, parts) in BACKINGS.items():
        dest = backing_path(song_id, remove)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.part.flac")
        cmd = ["ffmpeg", "-loglevel", "error", "-y"]
        for p in parts:
            cmd += ["-i", str(stems[p])]
        cmd += ["-filter_complex", f"amix=inputs={len(parts)}:normalize=0:duration=longest",
                "-c:a", "flac", "-sample_fmt", "s32", str(tmp)]
        subprocess.run(cmd, check=True, capture_output=True, timeout=900)
        tmp.replace(dest)
        made[remove] = str(dest)
    keep = stems_dir(song_id)
    keep.mkdir(parents=True, exist_ok=True)
    for s in KEEP_STEMS:
        dest = keep / f"{s}.flac"
        tmp = keep / f".{s}.part.flac"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(stems[s]), "-c:a", "flac", "-sample_fmt", "s16", str(tmp)],
                       check=True, capture_output=True, timeout=900)
        tmp.replace(dest)
    return {"backings": made, "stems": str(keep)}


# ---------------------------------------------------------------- the waveform
WAVE_RANGE_DB = 30.0  # the waveform shows the loudest 30 dB: a mastered song is a brick in peaks


def _loudness(path, per_second, rate=4000):
    """RMS of every 1/per_second s of a file, in dB."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(rate),
                          "-f", "f32le", "-"], capture_output=True, timeout=300, check=True).stdout
    x = np.frombuffer(raw, dtype="<f4").astype(np.float64)
    step = rate // per_second
    n = len(x) // step
    rms = np.sqrt((x[: n * step].reshape(n, step) ** 2).mean(axis=1)) if n else np.zeros(0)
    return 20 * np.log10(rms + 1e-9), len(x) / rate


def peaks(record, per_second=20, cache=None, guitar=None):
    """The song's loudness every 1/per_second s (RMS, 0-255 over the loudest WAVE_RANGE_DB), and its
    guitar stem's on the same scale where the song has one (where the guitar plays shows).
    Cached by file version. -> {"duration", "rate", "peaks": [...], "guitar": [...] or []}."""
    import numpy as np
    record = Path(record)
    st = record.stat()
    guitar = Path(guitar) if guitar else stems_dir(record.stem) / "guitar.flac"
    gst = guitar.stat() if guitar.is_file() else None
    cache = Path(cache or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "guitarmood/peaks")
    key = cache / (f"{slug(record.stem)}-{st.st_size}-{st.st_mtime_ns}-{per_second}"
                   f"-{gst.st_mtime_ns if gst else 0}-rms.json")
    if key.exists():
        try:
            return json.loads(key.read_text())
        except ValueError:
            pass
    song_db, duration = _loudness(record, per_second)
    top = float(song_db.max()) if len(song_db) else 0.0

    def scale(db):
        return [int(v) for v in np.clip((db - top + WAVE_RANGE_DB) / WAVE_RANGE_DB * 255, 0, 255).round()]
    out = {"duration": round(duration, 2), "rate": per_second, "peaks": scale(song_db),
           "guitar": scale(_loudness(guitar, per_second)[0][: len(song_db)]) if gst else []}
    cache.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(out))
    return out


# ---------------------------------------------------------------- Sections
def sections_of(song_id):
    """The library's Sections made from this song, in the library's order."""
    rec = str(record_path(song_id))
    return [s for s in practice.library() if s["record"] == rec]


def run_in(bpm):
    return RUN_IN_BARS * 4 * 60.0 / bpm if bpm else RUN_IN_DEFAULT_S


KEEP = object()  # save_section's sound / pitch_st: as the Section had it (a new one: suggested)


def suggest_sound(song_id):
    """The preset a song's Sections start on (D100): its songs.csv row, its album's or its artist's
    preset (rig.suggest_sound), from the file's tags. -> {bank, switch, pc, name, why, record_st} or None."""
    import rig
    try:
        m = meta(record_path(song_id))
        return rig.suggest_sound(m.get("title") or song_id, m.get("artist", ""), m.get("album", ""))
    except (OSError, ValueError, StudioError, subprocess.TimeoutExpired):
        return None


def section_sound(sound):
    """A sound as a Section keeps it: {bank, switch, pc, name}, or None."""
    if not isinstance(sound, dict) or sound.get("bank") is None or sound.get("switch") is None:
        return None
    out = {"bank": int(sound["bank"]), "switch": int(sound["switch"])}
    if sound.get("pc") is not None:
        out["pc"] = int(sound["pc"])
    if sound.get("name"):
        out["name"] = str(sound["name"])
    return out


def save_section(song_id, name, first_note, end, cue=None, remove="guitar", section_id=None, bpm=None,
                 sound=KEEP, pitch_st=KEEP):
    """Save a Section of a song into the library (a new one, or section_id's). -> the Section.
    sound ({bank, switch, pc, name}, None for none) and pitch_st (semitones, None for none): the preset
    practice and filming start it on, and its record's pitch, which is only said (D100, D138); KEEP keeps the Section's, and a new
    Section gets the song's suggested preset (suggest_sound) and no pitch shift."""
    name = " ".join(str(name).split())
    if not name:
        raise StudioError("the Section needs a name")
    if remove not in BACKINGS:
        raise StudioError(f"the Backing removes {' or '.join(BACKINGS)}, not {remove!r}")
    record = record_path(song_id)
    first_note, end = float(first_note), float(end)
    cue = max(0.0, first_note - run_in(bpm)) if cue is None else float(cue)
    duration = meta(record)["duration"]
    if not 0 <= cue <= first_note < end:
        raise StudioError(f"the cue ({fmt(cue)}) and first note ({fmt(first_note)}) must come before the end ({fmt(end)})")
    if duration and end > duration + 0.05:
        raise StudioError(f"the end ({fmt(end)}) is past the song's end ({fmt(duration)})")
    lib_dir = practice.library_dir()
    lib_dir.mkdir(parents=True, exist_ok=True)
    existing = {f.stem: f for f in lib_dir.glob("*.json")}
    old = {}
    if section_id and section_id in existing:
        old = json.loads(existing[section_id].read_text())
        order = old.get("order", 999)
    else:
        base = slug(f"{song_id}-{name}") if not slug(name).startswith(song_id) else slug(name)
        section_id, n = base, 2
        while section_id in existing:
            section_id, n = f"{base}-{n}", n + 1
        order = max([json.loads(f.read_text()).get("order", 0) for f in existing.values()] + [0]) + 1
    s = {"name": name, "record": str(record), "cue": round(cue, 2), "first_note": round(first_note, 2),
         "end": round(end, 2), "backing_record": str(backing_path(song_id, remove)),
         "backing": {"remove": remove.split("+")}, "order": order}
    if bpm:
        s["bpm"] = round(float(bpm), 1)
    if sound is KEEP:
        sound = old.get("sound") if old else suggest_sound(song_id)
    if snd := section_sound(sound):
        s["sound"] = snd
    pitch_st = old.get("pitch_st") if pitch_st is KEEP else pitch_st
    if pitch_st not in (None, ""):  # 0 too: its record needs no shift
        s["pitch_st"] = max(-12, min(12, int(pitch_st)))
    path = lib_dir / f"{section_id}.json"
    import history  # undo (D69): the Section as it was, kept before it changes
    history.record("section", f"{'Edited' if path.exists() else 'New'} Section “{name}”", [path], section=section_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1) + "\n")
    tmp.replace(path)
    return {**s, "id": section_id}


def set_section_sound(section_id, sound=KEEP, pitch_st=KEEP):
    """Change only a saved Section's sound and/or its record's pitch (D100: STUDIO's SOUND row). -> the Section."""
    path = practice.library_dir() / f"{section_id}.json"
    try:
        s = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise StudioError(f"no Section {section_id!r} ({e})") from None
    if sound is not KEEP:
        s.pop("sound", None)
        if snd := section_sound(sound):
            s["sound"] = snd
    if pitch_st is not KEEP:
        s.pop("pitch_st", None)
        if pitch_st not in (None, ""):
            s["pitch_st"] = max(-12, min(12, int(pitch_st)))
    import history  # undo (D69)
    what = (s.get("sound") or {}).get("name") or "no preset"
    history.record("section", f"Section “{s.get('name', section_id)}” plays on {what}"
                   + (f", record at {s['pitch_st']:+d} st" if "pitch_st" in s else ""), [path], section=section_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1) + "\n")
    tmp.replace(path)
    return {**s, "id": section_id}


def delete_section(section_id):
    path = practice.library_dir() / f"{section_id}.json"
    if path.exists():
        import history  # undo (D69)
        try:
            name = json.loads(path.read_text()).get("name", section_id)
        except (OSError, ValueError):
            name = section_id
        history.record("section", f"Deleted Section “{name}”", [path], section=section_id)
    path.unlink(missing_ok=True)


def section_remove(s):
    """A saved Section's Backing as a BACKINGS key."""
    r = "+".join((s.get("backing") or {}).get("remove") or [])
    if r in BACKINGS:
        return r
    return "guitar+vocals" if str(s.get("backing_record", "")).endswith("no-guitar-no-vocals.flac") else "guitar"


# ---------------------------------------------------------------- shell
def main(argv):
    cmd = argv[1] if len(argv) > 1 else "songs"
    try:
        if cmd == "songs":
            for s in songs():
                j = s["job"]
                have = [r for r, p in s["backings"].items() if p]
                state = (f"Backing {j['state']} {round(100 * j.get('progress', 0))} % {j.get('note', '')}".strip()
                         if j and j["state"] != "done" else ("Backing: " + ", ".join(f"no {r.replace('+', ' or ')}" for r in have)
                                                             if have else "no Backing"))
                print(f"  {s['id']:28s} {s['title']} ({fmt(s['duration'])}) · {state}")
        elif cmd == "add" and len(argv) == 3:
            s = add_song(argv[2])
            print(f"Added {s['title']} as {s['id']} ({s['record']})" + (" · Backing queued" if s["job"] else ""))
        elif cmd == "queue" and len(argv) == 3:
            print(f"Queued {argv[2]}: {queue_backing(argv[2])['state']}")
        elif cmd == "worker":
            print(worker())
        elif cmd == "adopt" and len(argv) == 4:
            d = Path(argv[3]).expanduser()
            stems = {s: next((p for p in (d / f"{s}.wav", d / f"{s}.flac") if p.is_file()), None) for s in STEMS}
            print(json.dumps(adopt(argv[2], {k: v for k, v in stems.items() if v}), indent=1))
        else:
            print(__doc__.split("\n\n")[-1])
            return 2
    except StudioError as e:
        print(f"studio: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
