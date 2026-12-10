"""Find a Section by name: the studio's "Ask Claude" ("the unison, part 1") starts a headless Claude
Code job, built like VIBE's, that researches the song's structure, measures the song and its stems
(studio_analysis.py) and proposes where the part's first note and end are, with its reasons. The
owner listens, drags the markers and saves; nothing is saved by the job.

A job is a folder in ~/.cache/guitarmood/suggest/<id>/ (job.json, events.jsonl, stderr.log,
result.json), and the job runs there: it can read the repo and the songs but writes nowhere else.
It never plays audio or touches the rig.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from . import vibe
from .board import REPO

ROOT = Path(os.environ.get("GUITARMOOD_SUGGEST_DIR") or Path.home() / ".cache/guitarmood/suggest")
MODEL = os.environ.get("GUITARMOOD_SUGGEST_MODEL", vibe.MODEL)
ALLOWED = ["Read", "Write", "Glob", "Grep", "WebSearch", "WebFetch", "TodoWrite",
           "Bash(uv run:*)", "Bash(nice:*)", "Bash(ffprobe:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)",
           "Bash(tail:*)", "Bash(grep:*)", "Bash(python3:*)", "Bash(jq:*)"]
DENIED = [*vibe.DENIED, "Bash(git:*)", "Bash(gh:*)", "Bash(mpv:*)", "Bash(ffplay:*)", "Bash(paplay:*)", "Bash(aplay:*)"]

SYSTEM = """You find one Section of a song for the owner's YouTube Shorts practice (GuitarMood's song studio).
The owner plays guitar along with it, slowed down, and films a Short of it.

The song: {title} by {artist} ({duration}), studio id `{song_id}`, file {record}.
The part they asked for, in their words: "{part}"
{known}
1. Research the song's structure: what this part is (a riff, a solo, a unison with the keys...), roughly
   when it comes and how long it lasts. Tabs, Songsterr, Wikipedia, fan breakdowns with timestamps.
   Timestamps online are often for another edit: they tell you what to look for, the audio says where.
2. Measure: `nice -n 19 uv run {repo}/studio_analysis.py overview {song_id}` (tempo, bars, segments,
   the song's and its guitar/vocals/drums stems' levels), then `... bars {song_id} FROM TO` around the
   candidates. In unisons Demucs may put the keys in the guitar stem; trust the structure and the drums.
3. first_note = the bar start where the part's first note lands; end = the bar start just after its
   last note (let a final chord ring a bar). If it runs past 55 s, a Short can't hold it: propose its
   first half that ends on a phrase, and say where the rest would start.
4. remove: "guitar+vocals" when the vocals stem sings inside the window (louder than about -30 dB),
   else "guitar".
5. Write {result} as JSON, then stop:
   {{"name": "<song> <part>", "first_note": seconds, "end": seconds, "bpm": number,
     "remove": "guitar" or "guitar+vocals", "confidence": "high" | "medium" | "low",
     "why": "two to four sentences for the owner: what is in the window and how you know",
     "sources": ["url", ...]}}
Never play audio and never touch the rig, the repo or the owner's files: you only read, measure and
write that one file. Be quick: this is a few minutes' job, not a research project.
"""


def _known(song_id):
    import studio
    rows = [f"  {s['name']}: first note {studio.fmt(s.get('first_note', s['cue']))}, end {studio.fmt(s['end'])}"
            for s in studio.sections_of(song_id)]
    return ("Sections already saved from this song (\"part 2\" may mean the one after these):\n" + "\n".join(rows) + "\n"
            if rows else "")


def start(song_id, part):
    """Start a job for one named part of a studio song. -> its status."""
    import studio
    part = " ".join(str(part).split())
    if not part:
        raise ValueError("name the part: \"the solo\", \"the unison, part 1\"...")
    if not shutil.which("claude"):
        raise RuntimeError("Claude Code (`claude`) is not installed or not on PATH")
    s = studio.song(song_id)
    job_id = time.strftime("%Y%m%d-%H%M%S-") + vibe.slug(f"{song_id}-{part}", 40)
    d = ROOT / job_id
    d.mkdir(parents=True)
    system = SYSTEM.format(title=s["title"], artist=s["artist"] or "artist unknown", duration=studio.fmt(s["duration"]),
                           song_id=song_id, record=s["record"], part=part.replace('"', "'"), known=_known(song_id),
                           repo=REPO, result=d / "result.json")
    cmd = ["claude", "-p", f"Find \"{part}\" in {s['title']}.", "--model", MODEL,
           "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--append-system-prompt", system, "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED]
    with (d / "events.jsonl").open("w") as out, (d / "stderr.log").open("w") as err:
        proc = subprocess.Popen(cmd, cwd=d, stdout=out, stderr=err, stdin=subprocess.DEVNULL, start_new_session=True)
    job = {"id": job_id, "song": song_id, "part": part, "created": time.time(), "pid": proc.pid, "model": MODEL}
    (d / "job.json").write_text(json.dumps(job, indent=1))
    return status(job_id)


def _final_json(job_id):
    """The proposal from the job's last message, when it couldn't write result.json."""
    final = ""
    try:
        with (ROOT / job_id / "events.jsonl").open() as fh:
            for line in fh:
                if '"type":"result"' in line.replace(" ", ""):
                    final = json.loads(line).get("result") or ""
    except (OSError, ValueError):
        return None
    for block in re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", final, re.S) or re.findall(r"(\{.*\})", final, re.S):
        try:
            return json.loads(block)
        except ValueError:
            continue
    return None


def result(job_id):
    """The proposal, checked: numbers where numbers belong, first note before end. None if not (yet)."""
    try:
        try:
            r = json.loads((ROOT / job_id / "result.json").read_text())
        except (OSError, ValueError):
            r = _final_json(job_id)
            if r is None:
                return None
        out = {"name": " ".join(str(r.get("name", "")).split()), "first_note": float(r["first_note"]),
               "end": float(r["end"]), "bpm": float(r["bpm"]) if r.get("bpm") else 0.0,
               "remove": r.get("remove") if r.get("remove") in ("guitar", "guitar+vocals") else "guitar",
               "confidence": str(r.get("confidence", "")), "why": str(r.get("why", ""))[:800],
               "sources": [str(u) for u in (r.get("sources") or [])][:6]}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return out if 0 <= out["first_note"] < out["end"] else None


def status(job_id):
    d = ROOT / job_id
    job = json.loads((d / "job.json").read_text())
    res = result(job_id)
    if vibe._alive(job.get("pid")):
        state = "running"
    elif res:
        state = "done"
    elif job.get("cancelled"):
        state = "cancelled"
    else:
        state = "failed"
    error = ""
    if state == "failed":
        err = (d / "stderr.log").read_text()[-300:] if (d / "stderr.log").exists() else ""
        error = err.strip() or ("result.json is missing or not a Section" if (d / "events.jsonl").exists() else "it didn't start")
    return {**job, "state": state, "result": res, "error": error,
            "elapsed": round(time.time() - job["created"]) if state == "running" else None}


def latest(song_id):
    """The newest job for a song (its proposal stays until the next one). -> status or None."""
    if not ROOT.is_dir():
        return None
    ids = sorted((d.name for d in ROOT.iterdir() if (d / "job.json").is_file()), reverse=True)
    for job_id in ids:
        try:
            if json.loads((ROOT / job_id / "job.json").read_text()).get("song") == song_id:
                return status(job_id)
        except (OSError, ValueError):
            continue
    return None


def log(job_id, n=40):
    return vibe.event_lines(ROOT / job_id / "events.jsonl", n)


def cancel(job_id):
    path = ROOT / job_id / "job.json"
    job = json.loads(path.read_text())
    if vibe._alive(job.get("pid")):
        try:
            os.killpg(job["pid"], signal.SIGTERM)
        except OSError:
            pass
    job["cancelled"] = True
    path.write_text(json.dumps(job, indent=1))
