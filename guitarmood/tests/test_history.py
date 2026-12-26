"""Undo for every edit (history.py, history_bridge.py, vibe.revert_install; experiments D69)."""

import json
import os
import subprocess
import time

import pytest

from guitarmood import calibrate, vibe
from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path

import history  # noqa: E402

guitars = calibrate.guitars


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("GUITARMOOD_HISTORY", str(tmp_path / "history"))
    return tmp_path / "history"


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def edit(path, text, title):
    history.record("section", title, [path])
    path.write_text(text)


# ------------------------------------------------------------------ the store
def test_an_edit_is_undone_and_redone_and_a_new_file_is_removed(store, tmp_path):
    f = tmp_path / "a.json"
    edit(f, "one", "New a")
    edit(f, "two", "Edited a")
    assert [m["title"] for m in history.entries()] == ["Edited a", "New a"]

    history.undo_files(history.last_undoable()["id"])
    assert f.read_text() == "one"
    assert history.entries()[0]["title"] == "Undo: Edited a"
    history.undo_files(history.last_undoable()["id"])  # Ctrl+Z again walks further back
    assert not f.exists(), "undoing the file's creation removes it"

    history.undo_files(history.last_redoable()["id"])  # redo, newest undo first
    assert f.read_text() == "one"
    history.undo_files(history.last_redoable()["id"])
    assert f.read_text() == "two"
    assert history.last_redoable() is None
    history.undo_files(history.last_undoable()["id"])  # and the redo is undoable again
    assert f.read_text() == "one"


def test_a_fresh_edit_after_an_undo_ends_redo(store, tmp_path):
    f = tmp_path / "a.json"
    edit(f, "one", "New a")
    edit(f, "two", "Edited a")
    history.undo_files(history.last_undoable()["id"])
    assert history.last_redoable()
    edit(f, "three", "Edited a again")
    assert history.last_redoable() is None
    with pytest.raises(ValueError):
        history.undo_files(history.entries()[-2]["id"])  # "Edited a": already undone


def test_the_store_keeps_the_newest_and_never_breaks_an_edit(store, tmp_path, monkeypatch):
    monkeypatch.setattr(history, "KEEP", 3)
    f = tmp_path / "a.json"
    for n in range(5):
        edit(f, str(n), f"edit {n}")
    assert [m["title"] for m in history.entries()] == ["edit 4", "edit 3", "edit 2"]
    store.rename(tmp_path / "moved")
    store.write_text("not a folder")  # the store can't be written
    assert history.record("section", "x", [f]) is None


# ------------------------------------------------------------------ what's recorded
def test_sections_saved_and_deleted_are_recorded_and_come_back(store, tmp_path, monkeypatch):
    import practice
    import studio
    monkeypatch.setattr(practice, "library_dir", lambda: tmp_path / "lib")
    monkeypatch.setattr(studio, "record_path", lambda song: tmp_path / "song.flac")
    monkeypatch.setattr(studio, "meta", lambda record: {"duration": 100.0})
    monkeypatch.setattr(studio, "backing_path", lambda song, remove: tmp_path / "backing.flac")
    s = studio.save_section("song", "the riff", 10.0, 20.0)
    studio.save_section("song", "the riff", 11.0, 21.0, section_id=s["id"])
    path = tmp_path / "lib" / f"{s['id']}.json"
    studio.delete_section(s["id"])
    assert [m["title"] for m in history.entries()] == ["Deleted Section “the riff”", "Edited Section “the riff”",
                                                       "New Section “the riff”"]
    history.undo_files(history.last_undoable()["id"])
    assert json.loads(path.read_text())["first_note"] == 11.0
    history.undo_files(history.last_undoable()["id"])
    assert json.loads(path.read_text())["first_note"] == 10.0


def test_a_guitar_change_and_delete_come_back_with_the_active_guitar(store):
    g = guitars.save({"id": guitars.new_id("Boden neck"), "name": "Boden neck"})
    guitars.save(g | {"match": {"gain_db": 2.0, "eq_db": [0, 0, 0, 0, 0, 0]}})
    guitars.set_active(g["id"])
    guitars.delete(g["id"])
    assert guitars.active_id() == "jp70" and guitars.get(g["id"]) is None
    assert history.entries()[0]["title"] == "Deleted guitar “Boden neck”"
    history.undo_files(history.last_undoable()["id"])
    assert guitars.active_id() == g["id"], "the delete had switched the guitar: the undo switches back"
    assert guitars.get(g["id"])["match"]["gain_db"] == 2.0
    history.undo_files(history.last_undoable()["id"])
    assert guitars.get(g["id"])["match"]["gain_db"] == 0.0


# ------------------------------------------------------------------ the panel's bridge
def test_the_panel_undoes_refreshes_and_restarts_after_a_tone_undo(store, tmp_path, qapp, monkeypatch):
    from guitarmood.history_bridge import History
    f = tmp_path / "a.json"
    edit(f, "one", "New a")
    calls, said = [], []
    h = History(after_sections=lambda: calls.append("sections"), restart=lambda: calls.append("restart"))
    h.said.connect(said.append)
    assert h.entries[0]["action"] == "Undo" and h.undoTitle == "New a" and h.redoTitle == ""
    h.undoLast()
    assert not f.exists() and calls == ["sections"] and said == ["Undone: New a"]
    assert [r["action"] for r in h.entries] == ["Redo", ""] and h.redoTitle == "New a"
    h.redoLast()
    assert f.read_text() == "one" and said[-1] == "Redone: New a"

    entry = history.record_install("Installed: brighter lead", 12, "abc123")
    monkeypatch.setattr(vibe, "revert_install", lambda e: calls.append(("revert", e)))
    h.refresh()
    assert h.entries[0]["pr"] == "12" and h.entries[0]["label"] == "TONE"
    assert h.entries[0]["restarts"]  # an install; a TONE word (cells) goes back live
    h.undo(entry)
    deadline = time.monotonic() + 15  # the revert runs on its own thread: wait for it, not for 200 spins (D98)
    while "restart" not in calls and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    assert ("revert", entry) in calls and calls[-1] == "restart"


# ------------------------------------------------------------------ a tone install, reverted for real
FAKE_GH = r"""#!/usr/bin/env python3
import subprocess, sys
a = sys.argv[1:]
if a[:2] == ["pr", "create"]:
    print("https://github.com/o/r/pull/7")
elif a[:2] == ["pr", "merge"]:
    subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], check=True)
elif a[:2] == ["pr", "view"]:
    out = subprocess.run(["git", "ls-remote", "origin", "main"], capture_output=True, text=True, check=True)
    print(out.stdout.split()[0])
"""


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(store, tmp_path, monkeypatch):
    """An origin with a base commit and an install on main, a clone as GuitarMood's checkout, a fake gh."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    git("init", "-q", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("clone", "-q", str(origin), str(clone), cwd=tmp_path)
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "t")):
        git("config", k, v, cwd=clone)
    git("checkout", "-q", "-b", "main", cwd=clone)
    (clone / "tone.csv").write_text("lead,drive,5\n")
    git("add", ".", cwd=clone)
    git("commit", "-q", "-m", "base", cwd=clone)
    (clone / "tone.csv").write_text("lead,drive,7\n")
    git("commit", "-q", "-am", "brighter lead", cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_COMMITTER_NAME", "t"),
                 ("GIT_AUTHOR_EMAIL", "t@example.invalid"), ("GIT_COMMITTER_EMAIL", "t@example.invalid")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(vibe, "REPO", clone)
    assert vibe.main_repo() == clone.resolve(), "never the real repository"
    return origin, clone


def test_an_install_is_undone_by_a_merged_revert(repo):
    origin, clone = repo
    entry = vibe._remember_install(6, "brighter lead", "job1")
    assert history.get(entry)["sha"] == git("rev-parse", "HEAD", cwd=clone)
    new = vibe.revert_install(entry)
    git("fetch", "-q", "origin", cwd=clone)
    assert git("show", "origin/main:tone.csv", cwd=clone) == "lead,drive,5"
    assert history.get(entry)["undone_by"] == new
    assert history.get(new)["title"] == "Undo: brighter lead" and history.get(new)["undoes"] == entry
    assert len(git("worktree", "list", cwd=clone).splitlines()) == 1, "the undo's worktree is gone"
    with pytest.raises(RuntimeError, match="already undone"):
        vibe.revert_install(entry)


def test_an_install_a_later_change_built_on_stays_put(repo):
    origin, clone = repo
    entry = vibe._remember_install(6, "brighter lead")
    (clone / "tone.csv").write_text("lead,drive,8\n")
    git("commit", "-q", "-am", "even brighter", cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    with pytest.raises(RuntimeError, match="undo that one first"):
        vibe.revert_install(entry)
    assert git("ls-remote", "origin", "main", cwd=clone).split()[0] == git("rev-parse", "HEAD", cwd=clone)
    assert not history.get(entry).get("undone_by")
    assert len(git("worktree", "list", cwd=clone).splitlines()) == 1
    assert "undo/" not in git("branch", "--list", cwd=clone)
