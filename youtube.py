# /// script
# requires-python = ">=3.10"
# dependencies = ["google-api-python-client>=2.150", "google-auth-oauthlib>=1.2"]
# ///
"""YouTube: publish a Keeper's rendered Short to the owner's guitar channel, always as PRIVATE.

After a Keeper is rendered (render.py writes <take dir>/short.mp4, short.json and thumb.jpg), this
uploads short.mp4 as a private Short (category Music, not made for kids), sets thumb.jpg as its
thumbnail, adds it to the band's playlist ("Dream Theater playthroughs", made private if missing),
posts the comment "Which section next?", writes <take dir>/youtube.json and sends a desktop
notification. The owner makes it public in the YouTube app: nothing goes public from code.
The title, description and tags are filled from the song; <take dir>/upload.json (GuitarMood's
SHORT preview writes it, D77) holds the owner's edits to them.

The YouTube Data API can't pin a comment (no method or field for it), so the notification says
pinning is one tap in the app.

Sign-in is a one-time Google OAuth (installed app, loopback redirect, one scope: youtube.force-ssl,
the only one that covers upload, playlists and comments). The owner's client secret lives at
~/.config/guitarmood/youtube/client_secret.json and the refreshable token at token.json (0600);
GUITARMOOD_YOUTUBE overrides the folder. Neither is ever printed.

  uv run youtube.py setup-help                one-time Google Cloud setup, step by step
  uv run youtube.py auth                      sign in (opens the browser)
  uv run youtube.py status                    signed in or not, and which channel
  uv run youtube.py publish TAKE_DIR [--dry-run] [--again]
  uv run youtube.py finish TAKE_DIR           retry what's missing (playlist, comment, thumbnail)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
COMMENT = "Which section next?"
CATEGORY_MUSIC = "10"
MAX_SECONDS = 60.0  # over 60 s, any Content ID claim blocks a Short worldwide (Shorts plan)
GUITARISTS = {"Dream Theater": "John Petrucci"}  # the band's hashtag guitarist; a Section's "guitarist" wins
PROCESS_TIMEOUT, PROCESS_POLL = 900.0, 15.0  # a Short's custom thumbnail waits for processing
RETRY_STATUS = {500, 502, 503, 504}
CHUNK = 8 * 1024 * 1024


class YouTubeError(Exception):
    pass


def config_dir():
    return Path(os.environ.get("GUITARMOOD_YOUTUBE", "~/.config/guitarmood/youtube")).expanduser()


def client_secret_path():
    return config_dir() / "client_secret.json"


def token_path():
    return config_dir() / "token.json"


# ---------------------------------------------------------------- metadata (pure)

def _clean_artist(name):
    """'Dream Theater - Topic' (YouTube Music's auto channels) -> 'Dream Theater'."""
    return re.sub(r"\s*[-–]\s*Topic$", "", (name or "").strip())


def _hashtag(words):
    return "#" + re.sub(r"[^0-9a-z]", "", words.lower())


def _title_case(text):
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def metadata(section, tags):
    """A Section ({"name", ...}; optional "artist", "song", "part", "guitarist" override) and its
    Record's tags (ffprobe format tags) -> {"title", "description", "tags", "playlist", ...}.

    "In the Name of God unison, part 1" on a Dream Theater record ->
    "Dream Theater – In the Name of God (Unison, Part 1)"."""
    tags = {k.lower(): v for k, v in (tags or {}).items()}
    artist = section.get("artist") or _clean_artist(tags.get("artist") or tags.get("album_artist"))
    song = section.get("song") or (tags.get("title") or "").strip()
    name = section["name"].strip()
    if not artist or not song:
        raise YouTubeError(f"{name}: the Record has no {'artist' if not artist else 'title'} tag; "
                           "add \"artist\" and \"song\" to the Section")
    part = section.get("part")
    if part is None:
        rest = name[len(song):] if name.lower().startswith(song.lower()) else name
        part = _title_case(rest.strip(" ,;:–-"))
    title = f"{artist} – {song}" + (f" ({part})" if part else "")
    if len(title) > 100 or "<" in title or ">" in title:
        raise YouTubeError(f"title not allowed by YouTube (over 100 characters or has < >): {title}")
    guitarist = section.get("guitarist", GUITARISTS.get(artist))
    hashtags = list(dict.fromkeys(["#guitar", _hashtag(artist)] + ([_hashtag(guitarist)] if guitarist else [])))
    keywords = list(dict.fromkeys(k for k in [artist, song, part, guitarist, "guitar", "playthrough"] if k))
    return {"title": title, "description": f"{title}\n\n{' '.join(hashtags)}", "tags": keywords,
            "playlist": f"{artist} playthroughs", "artist": artist, "song": song, "part": part,
            "hashtags": hashtags}


EDITABLE = ("title", "description", "tags")  # what the SHORT preview lets the owner change (D77)


def apply_edits(meta, edits):
    """The owner's edits (<take>/upload.json: title, description, tags) over the auto-filled metadata,
    held to YouTube's limits. -> the metadata to send."""
    out = dict(meta)
    for k in EDITABLE:
        v = (edits or {}).get(k)
        if v is None:
            continue
        if k == "tags":
            v = [t.strip() for t in (v.split(",") if isinstance(v, str) else v) if str(t).strip()]
        else:
            v = str(v).strip()
        out[k] = v
    t = out["title"]
    if not t or len(t) > 100 or "<" in t or ">" in t:
        raise YouTubeError(f"title not allowed by YouTube (empty, over 100 characters or has < >): {t!r}")
    if len(out["description"]) > 5000 or "<" in out["description"] or ">" in out["description"]:
        raise YouTubeError("description not allowed by YouTube (over 5000 characters or has < >)")
    if sum(len(x) + (2 if " " in x else 0) for x in out["tags"]) + max(0, len(out["tags"]) - 1) > 500:
        raise YouTubeError("tags over YouTube's 500 characters")
    return out


def fill(take_dir):
    """What a Take's Short would be published with: the song's metadata with the owner's edits.
    -> (metadata, the auto-fill's error or ""). With no artist/title tag and no edited title, the
    metadata is blank and the error says what to add."""
    take_dir, take = load_take(take_dir)
    section = take["section"]
    try:
        auto, error = metadata(section, record_tags(section.get("record", ""))), ""
    except YouTubeError as e:
        auto, error = {"title": "", "description": "", "tags": [], "playlist": "Guitar playthroughs", "artist": "",
                       "song": "", "part": None, "hashtags": ["#guitar"]}, str(e)
    edits = load_edits(take_dir)
    if error and not edits.get("title"):
        return auto, error
    try:
        return apply_edits(auto, edits), ""
    except YouTubeError as e:  # the owner's words as they typed them, and what YouTube won't take
        raw = {**auto, **{k: v for k, v in edits.items() if k != "tags"}}
        if "tags" in edits:
            raw["tags"] = [t.strip() for t in str(edits["tags"]).split(",") if t.strip()]
        return raw, str(e)


def load_edits(take_dir):
    try:
        e = json.loads((Path(take_dir) / "upload.json").read_text())
        return {k: e[k] for k in EDITABLE if k in e}
    except (OSError, ValueError, TypeError):
        return {}


def notification(record):
    """The desktop notification for a published Short: (summary, body)."""
    lines = [record["title"]]
    if record.get("playlist_id"):
        lines.append(f"Added to “{record['playlist']}”.")
    else:
        lines.append(f"Not in “{record['playlist']}” ({record.get('playlist_error', 'skipped')}): "
                     "`uv run youtube.py finish` retries it.")
    if record.get("comment_id"):
        lines.append(f"Commented “{COMMENT}”: pinning is one tap in the app (⋮ on the comment → Pin).")
    else:
        lines.append(f"Comment not posted ({record.get('comment_error', 'skipped')}): "
                     "`uv run youtube.py finish` retries it.")
    if record.get("thumbnail") != "set":
        lines.append(f"Thumbnail: {record.get('thumbnail') or 'none'}.")
    if record.get("dropped"):
        lines.append(f"Angle dropped during the Take: {', '.join(record['dropped'])}.")
    lines.append("It's private: make it public in the YouTube app.")
    return "Short uploaded (private)", "\n".join(lines)


# ---------------------------------------------------------------- local files

def record_tags(path):
    """The Record's format tags via ffprobe ({} when it can't be read)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(path)],
                             capture_output=True, text=True, timeout=30, check=False)
        return json.loads(out.stdout or "{}").get("format", {}).get("tags", {})
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, timeout=30, check=False)
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def load_take(take_dir):
    take_dir = Path(take_dir).expanduser().resolve()
    info = take_dir / "take.json"
    if not info.is_file():
        raise YouTubeError(f"{take_dir}: no take.json (is this a Take folder?)")
    take = json.loads(info.read_text())
    if not isinstance(take.get("section"), dict) or "name" not in take["section"]:
        raise YouTubeError(f"{info}: no Section in it")
    return take_dir, take


def notify(summary, body=""):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "GuitarMood", summary, body], capture_output=True, check=False)


def _write_json(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    tmp.replace(path)


# ---------------------------------------------------------------- Google (lazy imports)

def _load_credentials():
    """The saved credentials, refreshed if needed and saved back; None when not signed in."""
    path = token_path()
    if not path.is_file():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    creds = Credentials.from_authorized_user_file(str(path), SCOPES)
    if not creds.valid:
        if not creds.refresh_token:
            return None
        creds.refresh(Request())
        _save_credentials(creds)
    return creds


def _save_credentials(creds):
    d = config_dir()
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    path = token_path()
    tmp = path.with_name(".token.json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(creds.to_json())
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _build(creds):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _media(path, mimetype, resumable=True):
    from googleapiclient.http import MediaFileUpload
    return MediaFileUpload(str(path), mimetype=mimetype, chunksize=CHUNK if resumable else -1, resumable=resumable)


def client():
    """An authorized YouTube client, or YouTubeError telling the owner how to sign in."""
    try:
        creds = _load_credentials()
    except Exception as e:  # noqa: BLE001 - a revoked or expired refresh token: sign in again
        raise YouTubeError(f"the saved sign-in no longer works ({type(e).__name__}): run `uv run youtube.py auth`") from None
    if creds is None:
        hint = "" if client_secret_path().is_file() else " (first `uv run youtube.py setup-help`)"
        raise YouTubeError(f"not signed in to YouTube: run `uv run youtube.py auth`{hint}")
    return _build(creds)


def _status_code(e):
    code = getattr(e, "status_code", None) or getattr(getattr(e, "resp", None), "status", None)
    try:
        return int(code)
    except (TypeError, ValueError):
        return None


def _reason(e):
    """A short, token-free reason for an API error."""
    for d in getattr(e, "error_details", None) or []:
        if isinstance(d, dict) and d.get("reason"):
            return f"{_status_code(e)} {d['reason']}"
    return f"{_status_code(e) or type(e).__name__} {getattr(e, 'reason', '') or ''}".strip()


def channel_title(youtube):
    items = youtube.channels().list(part="snippet", mine=True).execute().get("items", [])
    return items[0]["snippet"]["title"] if items else None


def auth():
    """The browser sign-in (loopback redirect); saves token.json (0600). Returns the channel title."""
    secret = client_secret_path()
    if not secret.is_file():
        raise YouTubeError(f"no client secret at {secret}: see `uv run youtube.py setup-help`")
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
    creds = flow.run_local_server(port=0, open_browser=True, prompt="consent",
                                  authorization_prompt_message="Sign in in the browser: {url}",
                                  success_message="Signed in: you can close this tab and go back to the terminal.")
    _save_credentials(creds)
    return channel_title(_build(creds))


def status(youtube=None):
    """{"signed_in": bool, "channel": title or None, "client_secret": bool}; never raises."""
    out = {"signed_in": False, "channel": None, "client_secret": client_secret_path().is_file()}
    try:
        yt = youtube or client()
        out["channel"] = channel_title(yt)
        out["signed_in"] = True
    except Exception as e:  # noqa: BLE001 - status reports, it doesn't fail
        out["error"] = str(e) if isinstance(e, YouTubeError) else _reason(e)
    return out


# ---------------------------------------------------------------- publishing

def _transient(e):
    """A dropped connection or timeout (socket errors are OSError, httplib2 has its own)."""
    return isinstance(e, OSError) or type(e).__module__.split(".")[0] == "httplib2"


def _upload(youtube, video, meta, progress, sleep=time.sleep):
    body = {"snippet": {"title": meta["title"], "description": meta["description"], "tags": meta["tags"],
                        "categoryId": CATEGORY_MUSIC},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False},
            # since 2026-11-16 this no longer defaults to false: declare it, or the video is undeclared
            "paidProductPlacementDetails": {"hasPaidProductPlacement": False}}
    request = youtube.videos().insert(part="snippet,status,paidProductPlacementDetails", body=body,
                                      media_body=_media(video, "video/mp4"))
    response, tries = None, 0
    while response is None:
        try:
            st, response = request.next_chunk()
            tries = 0
            if st is not None:
                progress("upload", st.progress())
        except Exception as e:  # retry what's transient, raise the rest
            if _status_code(e) not in RETRY_STATUS and not _transient(e):
                raise
            tries += 1
            if tries > 8:
                raise
            sleep(min(2 ** tries, 60))
    progress("upload", 1.0)
    return response


def _wait_processed(youtube, video_id, progress, sleep=time.sleep):
    """Wait until YouTube has processed the video (a Short's custom thumbnail needs it): True/False."""
    deadline = time.monotonic() + PROCESS_TIMEOUT
    while True:
        items = youtube.videos().list(part="processingDetails,status", id=video_id).execute().get("items", [])
        if items:
            st = items[0].get("processingDetails", {}).get("processingStatus")
            if st == "succeeded" or items[0].get("status", {}).get("uploadStatus") == "processed":
                return True
            if st in ("failed", "terminated"):
                return False
        if time.monotonic() > deadline:
            return False
        progress("processing", None)
        sleep(PROCESS_POLL)


def find_or_create_playlist(youtube, name):
    token = None
    while True:
        page = youtube.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
        for p in page.get("items", []):
            if p["snippet"]["title"] == name:
                return p["id"]
        token = page.get("nextPageToken")
        if not token:
            break
    made = youtube.playlists().insert(part="snippet,status", body={
        "snippet": {"title": name, "description": "Guitar playthroughs, one Section at a time."},
        "status": {"privacyStatus": "private"}}).execute()
    return made["id"]


def _finish_steps(youtube, take_dir, record, progress, sleep=time.sleep):
    """Playlist, comment and thumbnail: each one done once, each failure noted, youtube.json saved after each."""
    out = take_dir / "youtube.json"
    vid = record["video_id"]
    if not record.get("playlist_item_id"):
        try:
            record["playlist_id"] = find_or_create_playlist(youtube, record["playlist"])
            item = youtube.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": record["playlist_id"], "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            record["playlist_item_id"] = item["id"]
            record.pop("playlist_error", None)
        except Exception as e:  # noqa: BLE001 - the Short is up; note it and go on
            record["playlist_error"] = _reason(e)
        progress("playlist", 1.0)
        _write_json(out, record)
    if not record.get("comment_id"):
        try:
            c = youtube.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": vid, "topLevelComment": {"snippet": {"textOriginal": COMMENT}}}}).execute()
            record["comment_id"] = c["id"]
            record.pop("comment_error", None)
        except Exception as e:  # noqa: BLE001
            record["comment_error"] = _reason(e)
        progress("comment", 1.0)
        _write_json(out, record)
    thumb = take_dir / "thumb.jpg"
    if record.get("thumbnail") != "set" and thumb.is_file():
        if not _wait_processed(youtube, vid, progress, sleep):
            record["thumbnail"] = "not set: YouTube hadn't finished processing; `uv run youtube.py finish` sets it"
        else:
            try:
                youtube.thumbnails().set(videoId=vid, media_body=_media(thumb, "image/jpeg", resumable=False)).execute()
                record["thumbnail"] = "set"
            except Exception as e:  # noqa: BLE001
                why = _reason(e)
                record["thumbnail"] = (f"not set ({why}): custom thumbnails need a verified channel "
                                       "(youtube.com/verify), or pick a frame in the app" if _status_code(e) == 403
                                       else f"not set ({why})")
        progress("thumbnail", 1.0)
        _write_json(out, record)
    return record


def publish(take_dir, progress=None, dry_run=False, again=False, youtube=None, send=None, sleep=time.sleep):
    """Upload a Take's short.mp4 as a private Short, then playlist, comment, thumbnail, youtube.json
    and a notification. Returns the youtube.json record (or, with dry_run, what would be sent)."""
    progress = progress or (lambda stage, fraction: None)
    take_dir, take = load_take(take_dir)
    video, out = take_dir / "short.mp4", take_dir / "youtube.json"
    if out.is_file() and not again:
        done = json.loads(out.read_text())
        raise YouTubeError(f"already published as {done.get('url')} (youtube.json); --again uploads it once more")
    if not video.is_file():
        raise YouTubeError(f"{video}: not rendered yet")
    seconds = duration(video)
    if seconds is not None and seconds > MAX_SECONDS:
        raise YouTubeError(f"{video.name} is {seconds:.1f} s: a Short over {MAX_SECONDS:.0f} s is blocked "
                           "worldwide by any Content ID claim")
    section = take["section"]
    meta, error = fill(take_dir)
    if error:
        raise YouTubeError(error)
    thumb = take_dir / "thumb.jpg"
    if dry_run:
        return {"dry_run": True, "video": str(video), "seconds": seconds, "thumbnail": str(thumb) if thumb.is_file() else None,
                "privacy": "private", "category": CATEGORY_MUSIC, "made_for_kids": False, "comment": COMMENT, **meta}
    yt = youtube or client()
    response = _upload(yt, video, meta, progress, sleep)
    vid = response["id"]
    privacy = response.get("status", {}).get("privacyStatus", "private")
    record = {"video_id": vid, "url": f"https://youtube.com/shorts/{vid}", "privacy": privacy,
              "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "title": meta["title"], "playlist": meta["playlist"], "playlist_id": None, "comment_id": None,
              "section": section.get("id"), "dropped": take.get("dropped") or []}
    _write_json(out, record)  # before anything else can fail: a re-run never uploads it twice
    if privacy != "private":  # never happens; never leave it anything but private
        yt.videos().update(part="status", body={"id": vid, "status": {"privacyStatus": "private",
                                                                          "selfDeclaredMadeForKids": False}}).execute()
        record["privacy"] = "private"
    record = _finish_steps(yt, take_dir, record, progress, sleep)
    (send or notify)(*notification(record))
    return record


def finish(take_dir, progress=None, youtube=None, send=None, sleep=time.sleep):
    """Retry the steps a publish couldn't do (playlist, comment, thumbnail) on an uploaded Short."""
    take_dir, _ = load_take(take_dir)
    out = take_dir / "youtube.json"
    if not out.is_file():
        raise YouTubeError(f"{take_dir}: not published yet (no youtube.json)")
    record = _finish_steps(youtube or client(), take_dir, json.loads(out.read_text()),
                           progress or (lambda stage, fraction: None), sleep)
    (send or notify)(*notification(record))
    return record


# ---------------------------------------------------------------- setup help

SETUP_HELP = """\
One-time setup: let this laptop upload to your guitar channel (about 10 minutes).
Checked against Google's docs in December 2026; the console's wording may drift.

Sign in at https://console.cloud.google.com with the Google account that owns the guitar channel.

A. The simple way: a Personal mode client (only your own account can use it: no app
   verification, no "unverified app" screen, and the sign-in doesn't expire after 7 days)
   1. Open https://console.cloud.google.com/auth/overview/personal
   2. Project: let it create "personal-mode-app" (or pick/create one in the drop-down).
   3. Select an Application type: Desktop app. Name it e.g. "GuitarMood".
   4. Tick the Terms of Service box, then Continue.
   5. In "OAuth client created", click Download JSON. Google shows the secret only this once.
   6. Enable the API in the same project: open
      https://console.cloud.google.com/apis/library/youtube.googleapis.com
      check the project picker at the top shows that project, and click Enable.

B. Only if Personal mode isn't offered, or `auth` fails with client_user_mismatch (e.g. the
   channel belongs to another account): an External app in Testing
   1. Create or pick a project, and enable YouTube Data API v3 as in A6.
   2. Open https://console.cloud.google.com/auth/overview and click Get started:
      App name "GuitarMood", your email as support email, Next; Audience: External, Next;
      contact email, Next; agree to the policy, Continue, Create.
   3. Audience page: under Test users click + Add users, add your Gmail address, Save.
   4. Clients page: + Create client, Application type Desktop app, Create, then Download JSON.
   Testing apps' sign-ins expire after 7 days (re-run `auth` before each Short). To stop that,
   click Publish app on the Audience page: it stays unverified (Google shows "Google hasn't
   verified this app": Advanced, then Go to GuitarMood), which is fine for your own use.

Then, on this laptop:
   mkdir -p ~/.config/guitarmood/youtube && chmod 700 ~/.config/guitarmood/youtube
   mv ~/Downloads/client_secret_*.json ~/.config/guitarmood/youtube/client_secret.json
   chmod 600 ~/.config/guitarmood/youtube/client_secret.json
   uv run youtube.py auth      (the browser opens: pick the guitar channel, allow access)
   uv run youtube.py status    (should name the guitar channel)

Good to know:
- Scope: one, youtube.force-ssl ("See, edit, and permanently delete your YouTube videos..."),
  because posting a comment needs it; it also covers upload, thumbnail and playlists.
- Quota: free. Uploads have their own daily bucket (100 a day by default); everything else
  shares 10,000 units a day, and a Short spends about 200 (playlist, comment, thumbnail: 50 each).
  One Short a week is nowhere near either limit.
- Private, then public in the app: since 2 November 2026 YouTube no longer locks uploads from
  unverified API projects to private (it did for projects created after 28 July 2020, and those
  locked videos could not be made public). Every Short goes up private, and you make it public
  in the YouTube app. If a Short ever shows "Locked" or "Private (locked)" in Studio, tell Claude.
- Custom thumbnails need a verified channel (https://www.youtube.com/verify, a phone number);
  without it the Short keeps a frame YouTube picks, and the notification says so.
- Pinning the comment: the API can't, so it's one tap in the app (the comment's ⋮ menu, Pin).
- To sign out: delete ~/.config/guitarmood/youtube/token.json, and remove the app's access at
  https://myaccount.google.com/connections
"""


def main(argv):
    args = argv[1:]
    cmd = args[0] if args else ""
    flags = {a for a in args[1:] if a.startswith("--")}
    rest = [a for a in args[1:] if not a.startswith("--")]

    def show(stage, fraction):
        print(f"{stage} {round(100 * fraction)} %" if fraction is not None else f"{stage} …", flush=True)

    try:
        if cmd == "setup-help":
            print(SETUP_HELP, end="")
        elif cmd == "auth":
            title = auth()
            print(f"Signed in to YouTube: {title or 'no channel on this account'}")
        elif cmd == "status":
            s = status()
            if s["signed_in"]:
                print(f"Signed in: {s['channel'] or 'no channel on this account'}")
            else:
                print(f"Not signed in: {s.get('error') or 'run `uv run youtube.py auth`'}")
                return 1
        elif cmd == "publish" and len(rest) == 1 and flags <= {"--dry-run", "--again"}:
            r = publish(rest[0], progress=show, dry_run="--dry-run" in flags, again="--again" in flags)
            if r.get("dry_run"):
                print(json.dumps(r, indent=1, ensure_ascii=False))
            else:
                print(f"Uploaded (private): {r['title']}\n{r['url']}\n" + notification(r)[1])
        elif cmd == "finish" and len(rest) == 1 and not flags:
            r = finish(rest[0], progress=show)
            print(notification(r)[1])
        else:
            print(__doc__.split("\n\n")[-1])
            return 2
    except YouTubeError as e:
        print(f"youtube: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
