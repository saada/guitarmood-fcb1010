"""Publishing a Short (youtube.py): titles from the real Section names, private upload, playlist,
comment, thumbnail, youtube.json, the notification, and never a token in output. Nothing reaches
Google: a fake client records every call, and the Google libraries are never imported."""

import json
import stat
import subprocess
from pathlib import Path

import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
import youtube  # noqa: E402

# The six Sections in ~/Music/fcb-rig/shorts/sections/ (2026-12-09) and their Records' tags (ffprobe)
DT = {"artist": "Dream Theater - Topic"}
REAL = [
    ("As I Am solo", "As I Am", "Dream Theater – As I Am (Solo)"),
    ("In the Name of God intro", "In the Name of God", "Dream Theater – In the Name of God (Intro)"),
    ("In the Name of God main riff", "In the Name of God", "Dream Theater – In the Name of God (Main Riff)"),
    ("In the Name of God unison, part 1", "In the Name of God", "Dream Theater – In the Name of God (Unison, Part 1)"),
    ("In the Name of God unison, part 2", "In the Name of God", "Dream Theater – In the Name of God (Unison, Part 2)"),
    ("In the Name of God solo", "In the Name of God", "Dream Theater – In the Name of God (Solo)"),
]
SECRET = "1//SECRET-REFRESH-TOKEN"


@pytest.mark.parametrize("name,song,title", REAL)
def test_titles_for_the_real_sections(name, song, title):
    m = youtube.metadata({"name": name}, {**DT, "title": song})
    assert m["title"] == title
    assert m["description"] == f"{title}\n\n#guitar #dreamtheater #johnpetrucci"
    assert m["playlist"] == "Dream Theater playthroughs"
    assert len(m["title"]) <= 100 and m["title"].index("(") <= 45  # artist and song in the first ~40 characters


def test_the_live_section_library_titles():
    """The owner's own library, read-only, when it's on this machine."""
    lib = Path("~/Music/fcb-rig/shorts/sections").expanduser()
    files = sorted(lib.glob("*.json"))
    if not files:
        pytest.skip("no Section library on this machine")
    for f in files:
        s = json.loads(f.read_text())
        tags = youtube.record_tags(s["record"]) if Path(s["record"]).is_file() else {}
        if not tags:
            continue
        title = youtube.metadata(s, tags)["title"]
        assert title.startswith(youtube._clean_artist(tags["artist"]) + " – ") and title.endswith(")")


def test_metadata_overrides_another_band_and_missing_tags():
    m = youtube.metadata({"name": "Aces High solo"}, {"artist": "Iron Maiden", "title": "Aces High"})
    assert m["title"] == "Iron Maiden – Aces High (Solo)"
    assert m["hashtags"] == ["#guitar", "#ironmaiden"]  # no guitarist known: two hashtags
    m = youtube.metadata({"name": "the harmony bit", "artist": "Iron Maiden", "song": "Powerslave",
                          "guitarist": "Adrian Smith"}, {})
    assert m["title"] == "Iron Maiden – Powerslave (The Harmony Bit)"
    assert m["hashtags"] == ["#guitar", "#ironmaiden", "#adriansmith"]
    assert youtube.metadata({"name": "x", "part": "Outro"}, {**DT, "title": "As I Am"})["title"] == "Dream Theater – As I Am (Outro)"
    with pytest.raises(youtube.YouTubeError, match="artist"):
        youtube.metadata({"name": "As I Am solo"}, {"title": "As I Am"})


# ---------------------------------------------------------------- a fake YouTube client

class FakeHttpError(Exception):
    def __init__(self, status, reason):
        super().__init__(f"<HttpError {status}>")
        self.status_code = status
        self.resp = type("Resp", (), {"status": status})()
        self.error_details = [{"reason": reason}]


class Upload:
    def __init__(self, result, fail=()):
        self.result, self.fail = result, list(fail)

    def next_chunk(self):
        if self.fail:
            raise self.fail.pop(0)
        return None, self.result


class Request:
    def __init__(self, result):
        self.result = result

    def execute(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeYouTube:
    """Records every call as ("resource.method", kwargs); replies come from `replies` (a value, an
    exception, or a callable of the kwargs)."""

    def __init__(self, **replies):
        self.calls = []
        self.replies = {"channels.list": {"items": [{"snippet": {"title": "Saada Guitar"}}]},
                        "videos.list": {"items": [{"processingDetails": {"processingStatus": "succeeded"}}]},
                        "playlists.list": {"items": []}, "playlists.insert": {"id": "PL1"},
                        "playlistItems.insert": {"id": "PI1"}, "commentThreads.insert": {"id": "C1"},
                        "thumbnails.set": {}, "upload_fail": ()}
        self.replies.update({k.replace("__", "."): v for k, v in replies.items()})
        self.uploads = 0

    def names(self):
        return [c[0] for c in self.calls]

    def call(self, name, kw):
        self.calls.append((name, kw))
        if name == "videos.insert":
            self.uploads += 1
            return Upload({"id": f"VID{self.uploads}", "status": {"privacyStatus": "private"}}, self.replies["upload_fail"])
        r = self.replies.get(name, {})
        return Request(r(kw) if callable(r) else r)

    def __getattr__(self, resource):
        fake = self

        class Resource:
            def __getattr__(self, method):
                return lambda **kw: fake.call(f"{resource}.{method}", kw)
        return lambda: Resource()


def video(path, seconds=1):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c=blue:s=16x16:r=2:d={seconds}",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@pytest.fixture
def take(tmp_path, monkeypatch):
    """A rendered Keeper of the unison, part 1, whose Record carries the real tags."""
    record = tmp_path / "in-the-name-of-god.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1",
                    "-metadata", "title=In the Name of God", "-metadata", "artist=Dream Theater - Topic", str(record)],
                   check=True)
    d = tmp_path / "takes" / "itnog-unison-1" / "20261209-201500"
    d.mkdir(parents=True)
    section = {"name": "In the Name of God unison, part 1", "record": str(record), "cue": 464.8,
               "first_note": 470.6, "end": 516.6, "id": "itnog-unison-1"}
    (d / "take.json").write_text(json.dumps({"take": 3, "section": section, "dropped": [], "keeper": True}))
    video(d / "short.mp4")
    (d / "thumb.jpg").write_bytes(b"\xff\xd8\xff fake jpeg")
    (d / "short.json").write_text("{}")
    monkeypatch.setattr(youtube, "_media", lambda path, mimetype, resumable=True: ("media", Path(path).name, mimetype))
    return d


def sent():
    box = []
    return box, lambda summary, body: box.append((summary, body))


def test_dry_run_sends_nothing_and_needs_no_sign_in(take):
    box, send = sent()
    r = youtube.publish(take, dry_run=True, send=send)  # no token, no client: never touched
    assert r["dry_run"] and r["privacy"] == "private" and r["comment"] == "Which section next?"
    assert r["title"] == "Dream Theater – In the Name of God (Unison, Part 1)"
    assert r["thumbnail"].endswith("thumb.jpg") and 0.5 < r["seconds"] < 1.5
    assert not (take / "youtube.json").exists() and box == []


def test_publish_uploads_private_then_playlist_comment_thumbnail(take):
    yt, (box, send), stages = FakeYouTube(), sent(), []
    r = youtube.publish(take, progress=lambda s, f: stages.append(s), youtube=yt, send=send, sleep=lambda s: None)
    assert yt.names() == ["videos.insert", "playlists.list", "playlists.insert", "playlistItems.insert",
                          "commentThreads.insert", "videos.list", "thumbnails.set"]
    up = yt.calls[0][1]
    assert up["media_body"] == ("media", "short.mp4", "video/mp4")
    assert up["body"]["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                    "containsSyntheticMedia": False}
    assert up["body"]["snippet"]["categoryId"] == "10"
    assert up["body"]["snippet"]["description"].endswith("#guitar #dreamtheater #johnpetrucci")
    assert up["body"]["paidProductPlacementDetails"] == {"hasPaidProductPlacement": False}
    made = yt.calls[2][1]["body"]
    assert made["snippet"]["title"] == "Dream Theater playthroughs" and made["status"]["privacyStatus"] == "private"
    item = yt.calls[3][1]["body"]["snippet"]
    assert item == {"playlistId": "PL1", "resourceId": {"kind": "youtube#video", "videoId": "VID1"}}
    comment = yt.calls[4][1]["body"]["snippet"]
    assert comment == {"videoId": "VID1", "topLevelComment": {"snippet": {"textOriginal": "Which section next?"}}}
    assert yt.calls[6][1]["videoId"] == "VID1" and yt.calls[6][1]["media_body"][1] == "thumb.jpg"

    saved = json.loads((take / "youtube.json").read_text())
    assert saved == r
    assert {k: saved[k] for k in ("video_id", "url", "playlist_id", "comment_id", "title", "privacy", "thumbnail")} == {
        "video_id": "VID1", "url": "https://youtube.com/shorts/VID1", "playlist_id": "PL1", "comment_id": "C1",
        "title": "Dream Theater – In the Name of God (Unison, Part 1)", "privacy": "private", "thumbnail": "set"}
    assert saved["uploaded_at"].endswith("+00:00")
    assert stages[0] == "upload" and {"playlist", "comment", "thumbnail"} <= set(stages)

    [(summary, body)] = box
    assert summary == "Short uploaded (private)"
    assert body.splitlines()[0] == r["title"]
    assert "pinning is one tap in the app" in body and "make it public in the YouTube app" in body
    assert "Thumbnail" not in body


def test_an_existing_playlist_is_reused_across_pages(take):
    pages = {None: {"items": [{"id": "PLx", "snippet": {"title": "Iron Maiden playthroughs"}}], "nextPageToken": "p2"},
             "p2": {"items": [{"id": "PLdt", "snippet": {"title": "Dream Theater playthroughs"}}]}}
    yt = FakeYouTube(playlists__list=lambda kw: pages[kw["pageToken"]])
    r = youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=lambda s: None)
    assert r["playlist_id"] == "PLdt" and "playlists.insert" not in yt.names()
    assert yt.names().count("playlists.list") == 2


def test_publishing_twice_is_refused_unless_again(take):
    yt = FakeYouTube()
    youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=lambda s: None)
    with pytest.raises(youtube.YouTubeError, match="already published as https://youtube.com/shorts/VID1"):
        youtube.publish(take, youtube=yt, send=lambda *a: None)
    assert yt.uploads == 1
    r = youtube.publish(take, youtube=yt, again=True, send=lambda *a: None, sleep=lambda s: None)
    assert yt.uploads == 2 and r["video_id"] == "VID2"
    assert json.loads((take / "youtube.json").read_text())["video_id"] == "VID2"


def test_a_failed_comment_is_noted_and_finish_retries_only_that(take):
    yt, (box, send) = FakeYouTube(commentThreads__insert=FakeHttpError(403, "forbidden")), sent()
    r = youtube.publish(take, youtube=yt, send=send, sleep=lambda s: None)
    assert r["comment_id"] is None and r["comment_error"] == "403 forbidden" and r["playlist_id"] == "PL1"
    assert "Comment not posted (403 forbidden)" in box[0][1] and "youtube.py finish" in box[0][1]

    yt2, (box2, send2) = FakeYouTube(), sent()
    r = youtube.finish(take, youtube=yt2, send=send2, sleep=lambda s: None)
    assert yt2.names() == ["commentThreads.insert"]  # no new upload, no second playlist entry, thumbnail already set
    assert r["comment_id"] == "C1" and "comment_error" not in r
    assert json.loads((take / "youtube.json").read_text())["comment_id"] == "C1"
    assert "pinning is one tap" in box2[0][1]


def test_a_thumbnail_needs_a_verified_channel(take):
    yt, (box, send) = FakeYouTube(thumbnails__set=FakeHttpError(403, "forbidden")), sent()
    r = youtube.publish(take, youtube=yt, send=send, sleep=lambda s: None)
    assert r["video_id"] == "VID1" and r["comment_id"] == "C1"
    assert r["thumbnail"].startswith("not set (403 forbidden)") and "verified channel" in r["thumbnail"]
    assert "Thumbnail: not set" in box[0][1]


def test_the_thumbnail_waits_for_processing(take, monkeypatch):
    states = iter(["processing", "processing", "succeeded"])
    yt = FakeYouTube(videos__list=lambda kw: {"items": [{"processingDetails": {"processingStatus": next(states)}}]})
    naps = []
    r = youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=naps.append)
    assert yt.names().count("videos.list") == 3 and r["thumbnail"] == "set" and len(naps) == 2


def test_the_upload_retries_a_transient_error(take):
    naps = []
    yt = FakeYouTube(upload_fail=[FakeHttpError(503, "backendError"), ConnectionResetError()])
    assert youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=naps.append)["video_id"] == "VID1"
    assert naps == [2, 4]  # backing off: 2 s, then 4 s


def test_a_forbidden_upload_is_not_retried_and_writes_nothing(take):
    yt = FakeYouTube(upload_fail=[FakeHttpError(403, "quotaExceeded")])
    with pytest.raises(FakeHttpError):
        youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=lambda s: None)
    assert not (take / "youtube.json").exists()


def test_a_short_over_60_seconds_is_refused(take):
    video(take / "short.mp4", seconds=61)
    yt = FakeYouTube()
    with pytest.raises(youtube.YouTubeError, match="61.0 s"):
        youtube.publish(take, youtube=yt)
    assert yt.calls == []


def test_not_rendered_and_not_a_take(take, tmp_path):
    (take / "short.mp4").unlink()
    with pytest.raises(youtube.YouTubeError, match="not rendered"):
        youtube.publish(take, dry_run=True)
    with pytest.raises(youtube.YouTubeError, match="take.json"):
        youtube.publish(tmp_path, dry_run=True)


def test_status_signed_out_and_in():
    s = youtube.status()
    assert s["signed_in"] is False and s["channel"] is None and s["client_secret"] is False
    assert "youtube.py auth" in s["error"]
    assert youtube.status(youtube=FakeYouTube()) == {"signed_in": True, "channel": "Saada Guitar", "client_secret": False}


class FakeCreds:
    token, refresh_token, client_secret, valid = "ya29.SECRET-ACCESS", SECRET, "SECRET-CLIENT", True

    def to_json(self):
        return json.dumps({"token": self.token, "refresh_token": self.refresh_token, "client_secret": self.client_secret})


def test_the_token_is_saved_0600_in_a_0700_folder():
    youtube._save_credentials(FakeCreds())
    path = youtube.token_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert json.loads(path.read_text())["refresh_token"] == SECRET
    assert not list(path.parent.glob(".*tmp"))


def test_no_secret_reaches_output_files_or_the_notification(take, monkeypatch, capsys):
    d = youtube.config_dir()
    d.mkdir(parents=True)
    (d / "client_secret.json").write_text(json.dumps({"installed": {"client_secret": "SECRET-CLIENT"}}))
    youtube._save_credentials(FakeCreds())
    yt, (box, send) = FakeYouTube(commentThreads__insert=FakeHttpError(400, "invalid")), sent()
    monkeypatch.setattr(youtube, "_load_credentials", lambda: FakeCreds())
    monkeypatch.setattr(youtube, "_build", lambda creds: yt)
    monkeypatch.setattr(youtube, "notify", send)
    assert youtube.main(["youtube.py", "status"]) == 0
    assert youtube.main(["youtube.py", "publish", str(take), "--dry-run"]) == 0
    assert youtube.main(["youtube.py", "publish", str(take)]) == 0
    assert youtube.main(["youtube.py", "publish", str(take)]) == 1  # refused: already published
    out = capsys.readouterr()
    text = out.out + out.err + (take / "youtube.json").read_text() + json.dumps(box)
    assert "Signed in: Saada Guitar" in out.out and "Uploaded (private)" in out.out and "already published" in out.err
    assert "SECRET" not in text and "ya29" not in text


def test_setup_help_names_the_path_the_scope_and_the_private_rule(capsys):
    assert youtube.main(["youtube.py", "setup-help"]) == 0
    text = capsys.readouterr().out
    for must in ("~/.config/guitarmood/youtube/client_secret.json", "youtube.googleapis.com", "Desktop app",
                 "Test users", "7 days", "youtube.force-ssl", "100 a day", "28 July 2020", "2 November 2026",
                 "Pin", "verify"):
        assert must in text, must
    assert youtube.main(["youtube.py", "nonsense"]) == 2


def test_youtube_py_keeps_google_out_of_guitarmood():
    """GuitarMood runs it as `uv run youtube.py`: its Google deps live in the script, not the app."""
    src = (Path(youtube.__file__)).read_text()
    assert "google-api-python-client" in src.split("# ///")[1]
    pyproject = (Path(youtube.__file__).parent / "guitarmood" / "pyproject.toml").read_text()
    assert "google" not in pyproject
