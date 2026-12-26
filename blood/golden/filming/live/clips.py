"""Makes the made-up clips, the Sections and the scratch HOME of a filming test: clips.py FOLDER [--places]. One ffmpeg at a time."""
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RATE, CUE, END = 48000, 2.0, 12.0


def ff(*args):
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)], check=True)


def wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(np.stack([x, x], 1), -1, 1) * 32767).astype("<i2").tobytes())


def notes(seconds):
    """Every quarter second, one of four pitches: the same each time, so what's played can be judged against it."""
    r = np.random.default_rng(1)
    return [(t, r.choice([110.0, 146.83, 196.0, 246.94])) for t in np.arange(0, seconds - 0.2, 0.25)]


def plucks(seconds, part, level, late=0.0, seed=0):
    r, n = np.random.default_rng(seed), int(seconds * RATE)
    x = np.zeros(n)
    for at, f in part:
        i = int((at + late + r.normal(0, 0.006)) * RATE)
        if 0 <= i < n:
            t = np.arange(min(n - i, RATE // 2)) / RATE
            x[i:i + len(t)] += level * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.12)
    return x + r.normal(0, 0.0008, n)


def clips(to):
    to.mkdir(parents=True, exist_ok=True)
    written = notes(16)
    song = plucks(16, written, 0.4)
    part = song[int(CUE * RATE):int(END * RATE)]
    lead = np.zeros(int(0.25 * RATE))
    guitar = np.concatenate([lead, plucks(END - CUE, [(t - CUE, f) for t, f in written], 0.35, late=0.012, seed=2)])
    wav(to / "rig-Rig_Print-1.wav", guitar)
    wav(to / "rig-DI-1.wav", guitar * 0.6)
    wav(to / "rig-Record_Print-1.wav", np.concatenate([lead, part]))
    work = to / "work"
    work.mkdir(exist_ok=True)
    wav(work / "song.wav", song)
    ff("-i", work / "song.wav", "-metadata", "title=Paper Lanterns", "-metadata", "artist=Vesper Lane", work / "lanterns.flac")
    # the Record without its guitar: something else quiet under it
    wav(work / "band.wav", plucks(16, [(t, 82.41) for t, _ in written], 0.25, seed=3))
    ff("-i", work / "song.wav", work / "guitar.flac")
    ff("-i", work / "band.wav", work / "backing.flac")
    heard = np.concatenate([np.zeros(int(0.4 * RATE)), guitar * 0.5 + np.concatenate([lead, part]) * 0.2])
    wav(work / "room.wav", heard)
    for name, color, end in (("fretboard", "testsrc2=s=360x640:r=30", "ts"), ("picking", "smptebars=s=360x640:r=30", "ts"), ("wide", "testsrc=s=640x360:r=30", "mkv")):
        out = ["-c:v", "libx264", "-preset", "ultrafast", "-g", "15"] if end == "ts" else ["-c:v", "mjpeg", "-q:v", "6"]
        snd = ["-c:a", "aac"] if end == "ts" else ["-c:a", "flac"]
        ff("-f", "lavfi", "-i", color, "-i", work / "room.wav", "-shortest", "-pix_fmt", "yuv420p" if end == "ts" else "yuvj420p", *out, *snd, *(["-f", "mpegts"] if end == "ts" else []), to / f"{name}.{end}")
        ff("-i", to / f"{name}.{end}", "-frames:v", "1", "-vf", "crop='min(iw,ih*9/16)':ih,scale=270:480", to / f"{name}.jpg")
    (to / "seconds").write_text("4\n")
    (to / "lose").write_text("picking:2\n")


def home(clips_, at, pause=1.0):
    """A HOME with one song, two Sections and three cameras."""
    shorts, records = at / "Music/fcb-rig/shorts", at / "Projects/shorts/records"
    for d in (shorts / "sections", records, at / ".config/guitarmood", at / ".cache", at / ".local/share"):
        d.mkdir(parents=True, exist_ok=True)
    record = records / "lanterns.flac"
    record.write_bytes((clips_ / "work/lanterns.flac").read_bytes())
    (records / "backing").mkdir(exist_ok=True)
    (records / "backing/lanterns.no-guitar.flac").write_bytes((clips_ / "work/backing.flac").read_bytes())
    (records / "stems/lanterns").mkdir(parents=True, exist_ok=True)
    (records / "stems/lanterns/guitar.flac").write_bytes((clips_ / "work/guitar.flac").read_bytes())
    for i, (sid, name, cue, end) in enumerate((("lanterns-solo", "Paper Lanterns: Solo", CUE, END), ("lanterns-verse", "Paper Lanterns: Verse", 3.0, 11.0))):
        (shorts / f"sections/{sid}.json").write_text(json.dumps({"name": name, "record": str(record), "cue": cue, "first_note": cue + 0.5, "end": end, "order": i, "bpm": 120}, indent=1) + "\n")
    (shorts / "angles.json").write_text(json.dumps([
        {"name": "fretboard", "kind": "srt", "port": 9001, "role": "fretboard"}, {"name": "picking", "kind": "srt", "port": 9002, "role": "picking"},
        {"name": "wide", "kind": "v4l2", "device": "/made/up/camera", "size": "1920x1080", "fps": 30, "role": "wide"}], indent=1) + "\n")
    (clips_ / "found.json").write_text(json.dumps([{"device": "/made/up/two", "label": "Made-up camera", "modes": ["1280x720@30", "1920x1080@30"]}]))
    for what in ("camera", "rig", "player"):
        f = clips_ / f"{what}.sh"
        f.write_text(f'#!/bin/sh\nFILM_CLIPS="{clips_}" exec python3 "{HERE / "stand_ins.py"}" {what} "$@"\n')
        f.chmod(0o755)
    place = {"shorts": str(shorts), "records": str(records), "cache": str(at / ".cache/guitarmood"), "trash": str(at / ".local/share/Trash"),
             "camera": str(clips_ / "camera.sh"), "rig": [str(clips_ / "rig.sh")], "player": [str(clips_ / "player.sh")], "found": str(clips_ / "found.json"),
             "clips": str(clips_), "channel": "Made-up Channel", "outbox": str(at / "would-have-sent.json"), "wide": 108, "high": 192, "kind": "x264", "pause": pause, "silent_ok": True}
    (at / ".config/guitarmood/film-place.json").write_text(json.dumps(place, indent=1) + "\n")
    return shorts


if __name__ == "__main__":
    to = Path(sys.argv[1]).resolve()
    os.umask(0o077)
    if not (to / "clips/lose").exists():
        clips(to / "clips")
    print(home(to / "clips", to / "home"))
