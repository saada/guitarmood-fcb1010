"""D75: a synthetic Shorts tree for the PIPELINE renders: thirteen songs, one at each stage (and the
in-between states: a Backing queued, one failed, a QC that found problems). Every song is a one-second
silent mp3 with title and artist tags, most with a cover image (ffmpeg's lavfi colour + text), so the
cards show titles and art the way real downloads do. Passes are SIMULATED log lines.

  python3 experiments/d75/fixture.py OUT_DIR       -> OUT_DIR/records, OUT_DIR/shorts/...
then point GuitarMood at it: SHORTS_RECORDS=OUT_DIR/records SHORTS_SECTION=OUT_DIR/shorts/section.json
"""

import json
import os
import subprocess
import sys
from pathlib import Path

RULE = 3  # coach.RULE

SONGS = [  # id, title, artist, cover colour (None: no art), stage
    ("pull-me-under", "Pull Me Under", "Dream Theater", "0x3b4261", "backing-queued"),
    ("the-trooper", "The Trooper", "Iron Maiden", None, "backing-failed"),
    ("eruption", "Eruption", "Van Halen", "0x9d7cd8", "backing"),
    ("hysteria", "Hysteria", "Def Leppard", "0xe0af68", "sections"),
    ("as-i-am", "As I Am", "Dream Theater", "0x7aa2f7", "practising"),
    ("in-the-name-of-god", "In the Name of God", "Dream Theater", "0xf7768e", "close"),
    ("back-in-black", "Back in Black", "AC/DC", "0x1a1b26", "ready"),
    ("panic-attack", "Panic Attack", "Dream Theater", "0x9ece6a", "filmed"),
    ("wingless-angels", "Wingless Angels", "Iron Maiden", "0x2ac3de", "rendered"),
    ("photograph", "Photograph", "Def Leppard", None, "qc-failed"),
    ("sweet-child", "Sweet Child o' Mine", "Guns N' Roses", "0xff9e64", "checked"),
    ("metropolis", "Metropolis Pt. 1", "Dream Theater", "0xbb9af7", "uploaded"),
    ("endless-sacrifice", "Endless Sacrifice", "Dream Theater", "0x73daca", "public"),
]
PARTS = {"sections": ["riff", "solo"], "practising": ["solo"], "close": ["intro", "main riff", "unison, part 1", "unison, part 2"],
         "ready": ["riff", "solo"], "filmed": ["solo"], "rendered": ["solo"], "qc-failed": ["chorus riff"],
         "checked": ["solo"], "uploaded": ["solo"], "public": ["solo"]}
ORDER = ["backing-queued", "backing-failed", "backing", "sections", "practising", "close", "ready", "filmed", "rendered",
         "qc-failed", "checked", "uploaded", "public"]


def mp3(path, title, artist, colour):
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1"]
    if colour:
        cmd += ["-f", "lavfi", "-i", f"color=c={colour}:s=320x320:d=1", "-map", "0:a", "-map", "1:v", "-c:v", "png",
                "-frames:v", "1", "-disposition:v", "attached_pic"]
    cmd += ["-c:a", "libmp3lame", "-b:a", "32k", "-metadata", f"title={title}", "-metadata", f"artist={artist} - Topic", str(path)]
    subprocess.run(cmd, check=True)


def main(out):
    out = Path(out)
    rec, shorts = out / "records", out / "shorts"
    for d in (rec / "backing", shorts / "sections", shorts / "takes", shorts / "backing-queue"):
        d.mkdir(parents=True, exist_ok=True)
    log = []
    n = 0
    for k, (sid, title, artist, colour, stage) in enumerate(SONGS):
        f = rec / f"{sid}.mp3"
        if not f.exists():
            mp3(f, title, artist, colour)
        at = ORDER.index(stage)
        if at >= ORDER.index("backing"):
            for kind in ("no-guitar", "no-guitar-no-vocals"):
                (rec / "backing" / f"{sid}.{kind}.flac").write_bytes(b"fLaC")
        elif stage == "backing-queued":
            (shorts / "backing-queue" / f"{sid}.json").write_text(json.dumps(
                {"id": sid, "kind": "backing", "state": "waiting", "progress": 0.0, "note": "waits for the rig to close"}))
        else:
            (shorts / "backing-queue" / f"{sid}.json").write_text(json.dumps(
                {"id": sid, "kind": "backing", "state": "failed", "progress": 0.31,
                 "error": "Demucs failed (1): CUDA not available, and the CPU ran out of memory"}))
        secs = []
        for j, part in enumerate(PARTS.get(stage, [])):
            sec_id = f"{sid}-{part.replace(',', '').replace(' ', '-')}"
            secs.append(sec_id)
            (shorts / "sections" / f"{sec_id}.json").write_text(json.dumps(
                {"name": f"{title} {part}", "record": str(f), "cue": 10.0 + 60 * j, "first_note": 14.0 + 60 * j,
                 "end": 50.0 + 60 * j, "order": 10 * k + j}, indent=1))

        def passes(sec_id, speeds, day="2026-12-10"):
            nonlocal n
            for sp, clean in speeds:
                n += 1
                log.append({"t": f"{day}T{18 + n // 3600:02d}:{(n // 60) % 60:02d}:{n % 60:02d}", "section": sec_id,
                            "name": sec_id, "key": f"{f}|{sec_id}|{n}", "speed": sp, "loop": None, "rule": RULE,
                            "score": 92.0 if clean else 58.0, "clean": clean, "seconds": 40.0})
        if stage == "practising":
            passes(secs[0], [(0.6, False), (0.7, True), (0.75, False)])
        if stage == "close":
            passes(secs[0], [(1.0, True)] * 3)
            passes(secs[1], [(0.9, True), (1.0, True), (1.0, True)])
            passes(secs[2], [(0.8, False), (0.85, True), (0.9, False), (1.0, True)])
            passes(secs[3], [(0.75, False), (0.8, False)])
        if at >= ORDER.index("ready"):
            for s in secs:
                passes(s, [(1.0, True)] * 3)
        if at >= ORDER.index("filmed"):
            d = shorts / "takes" / secs[0] / "20261211-200000"
            d.mkdir(parents=True, exist_ok=True)
            (d / "take.json").write_text(json.dumps({"take": 2, "section": {"id": secs[0], "name": f"{title} {PARTS[stage][0]}",
                                                                           "record": str(f)},
                                                     "recorded": "2026-12-11 20:00:00", "keeper": True}))
            link = d.parent / "keeper"
            if not link.is_symlink():
                os.symlink(d.name, link)
            if at >= ORDER.index("rendered"):
                (d / "short.mp4").write_bytes(b"mp4")
            if stage == "qc-failed":
                (d / "qc.json").write_text(json.dumps({"ok": False, "problems": ["the guitar sits 4 dB under the Backing",
                                                                                 "a camera froze for 0.4 s at 0:31"]}))
            if at >= ORDER.index("checked"):
                (d / "qc.json").write_text(json.dumps({"ok": True, "problems": []}))
            if at >= ORDER.index("uploaded"):
                (d / "youtube.json").write_text(json.dumps({"video_id": "SIMULATED", "url": "https://youtube.com/shorts/SIMULATED",
                                                            "privacy": "public" if stage == "public" else "private"}))
    (shorts / "practice-log.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
    print(f"{len(SONGS)} songs, {len(log)} simulated passes in {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/d75-twelve")
