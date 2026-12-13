"""Every test runs against its own empty saved-guitars, covers and YouTube sign-in folders: never the owner's
~/.config/guitarmood (a test that reads the active guitar must not depend on, or migrate, theirs). Songs,
Sections, the pass log and Takes are tmp too: never ~/Projects/shorts/records or ~/Music/fcb-rig/shorts."""

import os

import pytest

# The rig's host is the owner's choice (~/Music/fcb-rig/host): tests run against the default, Qtractor,
# whatever is chosen on this machine. rig_host reads it once, at import, so before any test imports it.
os.environ["RIG_HOST"] = "qtractor"


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("guitarmood-config")
    monkeypatch.setenv("GUITARMOOD_GUITARS", str(base / "guitars"))
    monkeypatch.setenv("GUITARMOOD_COVERS", str(base / "covers"))
    monkeypatch.setenv("TONE3000_AUTH", str(base / "tone3000.json"))
    monkeypatch.setenv("GUITARMOOD_YOUTUBE", str(base / "youtube"))
    monkeypatch.setenv("GUITARMOOD_FCB_SETUP", str(base / "fcb-setup.json"))
    monkeypatch.setenv("GUITARMOOD_DROPS", str(base / "drops.jsonl"))  # never the owner's drop log
    monkeypatch.setenv("GUITARMOOD_SILENCE", "0")  # never a real pw-record tap on the rig
    monkeypatch.setenv("GUITARMOOD_REMOTE_HOST", "127.0.0.1")  # the phone remote never listens on the LAN in a test
    monkeypatch.setenv("GUITARMOOD_REMOTE_PORT", "0")
    monkeypatch.setenv("GUITARMOOD_REMOTE_CACHE", str(base / "remote"))
    monkeypatch.delenv("GUITARMOOD_REMOTE_TOKEN", raising=False)  # always a random one
    monkeypatch.setenv("GUITARMOOD_HISTORY", str(base / "history"))  # never the owner's undo history
    monkeypatch.setenv("GUITARMOOD_ONBOARDING", str(base / "onboarding.json"))  # GET STARTED's chip flag
    monkeypatch.setenv("GUITARMOOD_RESCORE", "0")  # PROGRESS never starts coach.py on its own (D72)
    monkeypatch.setenv("SHORTS_NO_WORKER", "1")  # a queued render (FILM IT keeps a Take, D76) never starts a worker
    monkeypatch.setenv("GUITARMOOD_FILM_THUMBS", str(base / "film-thumbs"))  # FILM IT's snapshots (D76)
    monkeypatch.delenv("GUITARMOOD_FILM_SHOTS", raising=False)
    # the songs, Sections, pass log and Takes GET STARTED reads (and any subprocess a test starts)
    monkeypatch.setenv("SHORTS_SECTION", str(base / "shorts" / "section.json"))
    monkeypatch.setenv("SHORTS_RECORDS", str(base / "records"))
    from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path
    import practice
    import studio
    monkeypatch.setattr(practice, "SECTION", base / "shorts" / "section.json")
    monkeypatch.setattr(studio, "RECORDS", base / "records")
