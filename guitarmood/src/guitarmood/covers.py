"""Album covers for the presets: each record's front cover from the Cover Art Archive.

rigs/albums/index.json maps a preset (by name) to the record it is after. The covers are copyrighted,
so they live on this machine only, in ~/.config/guitarmood/covers/ (GUITARMOOD_COVERS elsewhere),
never in the repo. `uv run --project guitarmood guitarmood covers` fetches the missing ones, and
GuitarMood fetches them in the background at launch. A preset with no cover shows none.

Lookup: MusicBrainz's release-group search (artist + title + type), preferring the group whose
first release year matches, then the Cover Art Archive's 500 px front image for that group.
MusicBrainz asks for one request a second and a User-Agent naming the client.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .board import REPO

ALBUMS = REPO / "rigs" / "albums" / "index.json"  # not rigs/*.json: tone3000 reads those as presets
UA = "GuitarMood/0.1 (a personal guitar-rig display; covers fetched once and kept locally)"
_cache = {}


def folder():
    return Path(os.environ.get("GUITARMOOD_COVERS") or Path.home() / ".config/guitarmood/covers")


def albums():
    try:
        data = json.loads(ALBUMS.read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def slug(record):
    return re.sub(r"[^a-z0-9]+", "-", f"{record['artist']} {record['album']}".lower()).strip("-")


def path_for(preset_name):
    """The cover file for a preset, or None (no album, or not fetched yet). Cached; refresh() clears."""
    if preset_name in _cache:
        return _cache[preset_name]
    rec = albums().get(preset_name)
    hit = None
    if rec:
        hit = next((p for p in (folder() / f"{slug(rec)}{ext}" for ext in (".jpg", ".png")) if p.is_file()), None)
    _cache[preset_name] = hit
    return hit


def uri_for(preset_name):
    p = path_for(preset_name)
    return p.as_uri() if p else ""


def refresh():
    _cache.clear()


def missing():
    """The distinct records whose cover isn't on disk yet."""
    seen, out = set(), []
    for rec in albums().values():
        s = slug(rec)
        if s not in seen and not any((folder() / f"{s}{ext}").is_file() for ext in (".jpg", ".png")):
            seen.add(s)
            out.append(rec)
    return out


def _get(url, timeout=20, tries=5):
    """GET with MusicBrainz manners: back off on 503 (its rate limit) and try again."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, image/*"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(), r.headers.get_content_type()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == tries - 1:
                raise
            time.sleep(2.0 * (attempt + 1))


def release_group(rec):
    """The MusicBrainz release-group id for a record, or None."""
    q = (f'releasegroup:"{rec["album"]}" AND artist:"{rec["artist"]}" '
         f'AND primarytype:{"single" if rec.get("type") == "single" else "album"}')
    data, _ = _get("https://musicbrainz.org/ws/2/release-group/?" + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": 10}))
    groups = json.loads(data).get("release-groups", [])
    if not groups:
        return None
    year = str(rec.get("year", ""))
    exact = [g for g in groups if (g.get("first-release-date") or "").startswith(year)]
    return (exact or groups)[0]["id"]


def fetch(rec, log=print):
    """Download one record's cover. -> the file, or None."""
    gid = release_group(rec)
    if not gid:
        log(f"  no MusicBrainz match: {rec['artist']} – {rec['album']}")
        return None
    try:
        data, kind = _get(f"https://coverartarchive.org/release-group/{gid}/front-500")
    except OSError as e:
        log(f"  no cover art for {rec['artist']} – {rec['album']} ({e})")
        return None
    if not kind.startswith("image/") or len(data) < 1000:
        log(f"  not an image for {rec['artist']} – {rec['album']} ({kind})")
        return None
    out = folder() / f"{slug(rec)}{'.png' if kind == 'image/png' else '.jpg'}"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(out)
    log(f"  {rec['artist']} – {rec['album']}: {out.name} ({len(data) // 1024} KB)")
    return out


def fetch_missing(log=print):
    """Fetch every missing cover, politely (one MusicBrainz request a second). -> how many landed."""
    got = 0
    for rec in missing():
        try:
            got += fetch(rec, log) is not None
        except OSError as e:  # offline, rate-limited: try again next launch
            log(f"  {rec['artist']} – {rec['album']}: {e}")
        time.sleep(1.1)
    refresh()
    return got


# ---------------------------------------------------------------- a song's own cover (TRACK PIPELINE, D75)
def _song_key(record):
    record = Path(record)
    st = record.stat()
    return folder() / "songs" / f"{record.stem}-{st.st_size}-{st.st_mtime_ns}"


def song_cover(record):
    """The cover art embedded in a song file (a YouTube Music or Bandcamp download carries one), as
    extracted by extract_song_cover: its path, or None (not extracted yet, or the file has none)."""
    try:
        key = _song_key(record)
    except OSError:
        return None
    hit = key.with_suffix(".jpg")
    return hit if hit.is_file() else None


def song_cover_tried(record):
    try:
        key = _song_key(record)
    except OSError:
        return True
    return key.with_suffix(".jpg").is_file() or key.with_suffix(".none").is_file()


def extract_song_cover(record, run=None):
    """Pull the embedded picture out of a song, scaled to 320 px, once per file version (ffmpeg, at
    idle priority). A file with none is remembered, so it isn't tried again. -> the path, or None."""
    import subprocess
    run = run or subprocess.run
    try:
        key = _song_key(record)
    except OSError:
        return None
    out = key.with_suffix(".jpg")
    if out.is_file():
        return out
    key.parent.mkdir(parents=True, exist_ok=True)
    tmp = key.parent / (key.name + ".part.jpg")
    try:
        r = run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(record), "-an", "-frames:v", "1",
                 "-vf", "scale=320:-2", str(tmp)], capture_output=True, timeout=30)
        ok = r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 500
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if ok:
        tmp.replace(out)
        return out
    tmp.unlink(missing_ok=True)
    key.with_suffix(".none").write_text("")
    return None


def main():
    todo = missing()
    print(f"{len(albums())} presets, {len(todo)} covers to fetch into {folder()}")
    n = fetch_missing()
    print(f"{n} fetched, {len(missing())} still missing")
    return 0 if not missing() else 1


if __name__ == "__main__":
    sys.exit(main())
