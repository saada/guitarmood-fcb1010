"""An ffmpeg whose cameras, microphones and phones are made up, for Python and Blood alike: named `ffmpeg` and first on PATH, it gets the
very command the real one would. A camera, a sound card or a phone in it is replaced by a moving test picture and a sound that hears the
Take late by a known time (room-NAME.wav), at three times life's speed. Anything else goes on to the real ffmpeg.

It never opens a device, a port or the network: what isn't one of its own is refused and written down in `refused`.

FILM_CLIPS is the folder with its sounds. In it, NAME.does says what goes wrong: "gone", "never", "silent", "stops S" or "stays S", for
every Take, or "stops S 2" for the second.
"""
import os
import sys
from pathlib import Path

CLIPS = Path(os.environ.get("FILM_CLIPS") or Path(__file__).resolve().parent)
REAL = "/usr/bin/ffmpeg"
PICTURES = {"fretboard": "testsrc2=s=360x640:r=30", "picking": "smptebars=s=360x640:r=30", "wide": "testsrc=s=640x360:r=30"}
# the devices and ports of clips.py's three cameras: a phone is asked on its own port, or on its relay's
MINE = {"/made/up/camera": "wide", "0.0.0.0:9001": "fretboard", "127.0.0.1:19001": "fretboard", "0.0.0.0:9002": "picking", "127.0.0.1:19002": "picking"}


def run(args):
    os.execv(REAL, ["ffmpeg", *args])


def note(name, words):
    with (CLIPS / name).open("a") as f:
        f.write(words + "\n")


def main(args):
    ins = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-i"]
    live = [x for x in ins if x.startswith(("srt:", "udp:", "/dev/", "hw:", "/made/up/"))] + [a for a in args if a in ("v4l2", "alsa", "pulse")]
    if not live:
        run(args)
    name = next((n for k, n in MINE.items() if k in ins[0]), "")
    if not name or any(x.startswith("hw:") and x != "hw:CARD=Made" for x in ins):
        note("refused", " ".join(args))
        sys.exit("refused: not a made-up camera")
    out = args[-1]
    does = (CLIPS / f"{name}.does").read_text().split() if (CLIPS / f"{name}.does").exists() else []
    does = does or [""]
    if out.startswith("udp:"):  # the relay
        note("relays", f"{name} {os.getpid()}")
        if does[0] == "away":
            sys.exit(1)
        os.execv("/usr/bin/sleep", [f"{CLIPS}/relay-{name}", "3600"])
    if "-frames:v" in args:
        if does[0] == "gone":
            sys.exit("No such file or directory")
        run(["-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", PICTURES[name], *args[args.index("-frames:v"):]])
    takes = len([d for d in Path(out).parent.parent.iterdir() if d.is_dir() and not d.is_symlink()])
    if len(does) > 2 and int(does[2]) != takes:
        does = [""]
    if does[0] == "never":
        sys.exit("Device or resource busy")
    if does[0] == "silent":
        os.execv("/usr/bin/sleep", [f"{CLIPS}/silent-{name}", "3600"])
    ends = ["-t", does[1]] if does[0] in ("stops", "stays") else []
    made = ["-v", "error", "-nostdin", "-y", "-readrate", "3", "-f", "lavfi", "-i", PICTURES[name], "-readrate", "3", "-i", str(CLIPS / f"room-{name}.wav"),
            "-map", "0:v", "-map", "1:a", "-threads", "1", *ends]
    made += ["-c:v", "mjpeg", "-q:v", "6", "-pix_fmt", "yuvj420p", "-c:a", "flac"] if out.endswith(".mkv") else ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "15", "-c:a", "aac", "-f", "mpegts"]
    if does[0] == "stays":  # the phone went, and its recorder waits for it
        import subprocess
        import time
        p = subprocess.Popen([REAL, *made, "-flush_packets", "1", out], start_new_session=False)
        p.wait()
        time.sleep(3600)
    run([*made, "-flush_packets", "1", out])


if __name__ == "__main__":
    main(sys.argv[1:])
