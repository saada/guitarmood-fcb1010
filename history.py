"""Undo for every edit (experiments D69): Sections, guitar profiles, and VIBE installs.

Every change the owner makes through GuitarMood is a file or a merged PR, so each one is kept as an
entry they can take back from the HISTORY panel (H), or the last one with Ctrl+Z:
  - a file edit ("section", "guitar", "tab": a correction on the NOTES tab, D78): `record()` copies each file as it was, just before the write
    (or notes that it didn't exist). Undo puts those copies back, after recording the files as they
    are now as an entry of its own, so an undo can be undone too (redo).
  - a VIBE install ("tone"): `record_install()` keeps the PR and its squash commit on main. Undo is a
    revert PR (vibe.revert_install), merged, and the same restart as an install, which updates the
    launcher checkout and rebuilds presets and session.
  - a pedalboard knob turned or reset ("knob", D92): `record(..., cells=[...])` keeps the tone.csv
    cells it will write, as text, not the file, because tone.csv is shared (other knobs, other
    presets, a VIBE install pulled in since). Undo puts back those cells only (knobs.write_cells);
    GuitarMood then plays them (history_bridge, turns.apply_knobs).
  - a TONE word or a words reset ("tone" with cells, D102): kept and undone like a knob, its cells
    the ones `tone3000.py tune` moves; GuitarMood plays them (tone_bridge). A "tone" entry without
    cells is a VIBE install.

The store is GUITARMOOD_HISTORY (default ~/.local/state/guitarmood/history): one folder per entry,
meta.json and the saved copies. The newest KEEP entries are kept.
"""

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

KEEP = 300
_lock = threading.Lock()


def root():
    return Path(os.environ.get("GUITARMOOD_HISTORY", "~/.local/state/guitarmood/history")).expanduser()


def _write_meta(d, meta):
    tmp = d / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=1) + "\n")
    tmp.replace(d / "meta.json")


def _new_dir():
    ns = time.time_ns()  # the name sorts in time order, to the nanosecond
    d = root() / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(ns / 1e9))}-{ns % 10**9:09d}-{uuid.uuid4().hex[:4]}"
    d.mkdir(parents=True)
    return d


def _prune():
    dirs = sorted((p for p in root().iterdir() if p.is_dir()), key=lambda p: p.name)
    for d in dirs[:-KEEP]:
        shutil.rmtree(d, ignore_errors=True)


def record(kind, title, paths, **extra):
    """Before changing `paths`: keep each as it is now. -> the entry's id (None if the store can't be
    written: an edit never fails because its history couldn't be kept)."""
    try:
        with _lock:
            d = _new_dir()
            files = []
            for n, p in enumerate(Path(x).expanduser().resolve() for x in paths):
                saved = None
                if p.is_file():
                    saved = f"{n}.bak"
                    shutil.copy2(p, d / saved)
                files.append({"path": str(p), "saved": saved})
            meta = {"id": d.name, "t": time.time(), "kind": kind, "title": title, "files": files, **extra}
            _write_meta(d, meta)
            _prune()
            return d.name
    except OSError:
        return None


def record_install(title, pr, sha, job_id="", **extra):
    """A VIBE install landed on main as squash commit `sha` (PR `pr`): undone by reverting it."""
    try:
        with _lock:
            d = _new_dir()
            meta = {"id": d.name, "t": time.time(), "kind": "tone", "title": title, "files": [],
                    "pr": pr, "sha": sha, "job": job_id, **extra}
            _write_meta(d, meta)
            _prune()
            return d.name
    except OSError:
        return None


def get(entry_id):
    try:
        return json.loads((root() / entry_id / "meta.json").read_text())
    except (OSError, ValueError):
        return None


def entries(limit=100):
    """Newest first."""
    if not root().is_dir():
        return []
    out = []
    for d in sorted((p for p in root().iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)[:limit]:
        m = get(d.name)
        if m:
            out.append(m)
    return out


def mark(entry_id, **fields):
    with _lock:
        m = get(entry_id)
        if m:
            m.update(fields)
            _write_meta(root() / entry_id, m)


def undo_files(entry_id):
    """Put a file entry's saved copies back (a file that didn't exist is removed), or a cell entry's
    cells. The files or cells as they are now become an entry of their own first, so this can be
    undone. -> the new entry's id."""
    m = get(entry_id)
    if not m or not cell_or_file(m):
        raise ValueError(f"no file entry {entry_id}")
    if m.get("undone_by"):
        raise ValueError("already undone")
    is_undo = not m.get("is_undo")  # undoing an undo is a redo
    title = "Undo: " + m["title"] if is_undo else m["title"][len("Undo: "):]
    if "cells" in m:
        return _undo_cells(m, title, is_undo)
    new = record(m["kind"], title, [f["path"] for f in m["files"]], undoes=entry_id, is_undo=is_undo)
    src = root() / entry_id
    for f in m["files"]:
        p = Path(f["path"])
        if f["saved"]:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".undo-tmp")
            shutil.copy2(src / f["saved"], tmp)
            tmp.replace(p)
        else:
            p.unlink(missing_ok=True)
    mark(entry_id, undone_by=new)
    return new


def _undo_cells(m, title, is_undo):
    import knobs  # the repo's: the tone.csv cell writer (lazy: it loads tone3000)

    now = [dict(c, text=knobs.read_cell(c["row"], c["col"], c["path"])) for c in m["cells"]]
    keep = {k: m[k] for k in ("stem", "knobs", "pc", "word", "diff") if k in m}
    new = record(m["kind"], title, [], cells=now, undoes=m["id"], is_undo=is_undo, **keep)
    by_row = {}
    for c in m["cells"]:
        by_row.setdefault((c["path"], c["row"]), {})[c["col"]] = c["text"]
    for (path, row), values in by_row.items():
        knobs.write_cells(row, values, path)
    mark(m["id"], undone_by=new)
    return new


UNDOABLE = ("section", "guitar", "tab", "knob", "tone")


def cell_or_file(m):
    """Undone by putting files or cells back (every kind but a VIBE install: a "tone" entry with no cells)."""
    return m["kind"] != "tone" or bool(m.get("cells"))


def last_undoable(kinds=UNDOABLE):
    """Ctrl+Z: the newest edit (or redo) not yet undone, so pressing it again walks further back."""
    return next((m for m in entries() if m["kind"] in kinds and cell_or_file(m) and not m.get("undone_by")
                 and not m.get("is_undo")), None)


def last_redoable(kinds=UNDOABLE):
    """Ctrl+Shift+Z: the newest undo not yet redone, walking back over redos; a fresh edit after the
    undos ends redo, as in any editor."""
    for m in entries():
        if m["kind"] not in kinds or not cell_or_file(m):
            continue
        if m.get("is_undo"):
            if not m.get("undone_by"):
                return m
            continue
        if m.get("undoes"):  # a redo
            continue
        return None
    return None
