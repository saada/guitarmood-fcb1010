# /// script
# requires-python = ">=3.10"
# ///
"""The desktop's trash (experiments D140): a Take goes there, never away for good. `gio trash` does it, or without gio
the freedesktop.org rules here. Either way it's a rename on the Take's own disk: whole in one place or the other,
whatever stops it. Nothing is ever deleted or copied: if the trash can't be used, it raises and the folder stays.

GUITARMOOD_TRASH=DIR stands in for ~/.local/share (the tests')."""

import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote


class TrashError(RuntimeError):
    pass


def data_dir():
    return Path(os.environ.get("GUITARMOOD_TRASH") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def put(path):
    """Move a file or folder to the trash, or raise TrashError with it still in place."""
    path = Path(path).absolute()
    try:
        if gio := shutil.which("gio"):
            data_dir().mkdir(parents=True, exist_ok=True)
            own = os.environ.get("GUITARMOOD_TRASH")  # gio asks which disk HOME is on
            r = subprocess.run([gio, "trash", str(path)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                               env={**os.environ, "XDG_DATA_HOME": str(data_dir()), **({"HOME": own} if own else {})})
            if r.returncode:
                raise TrashError(f"the trash can't be used ({(r.stderr.strip().splitlines() or ['gio failed'])[-1].removeprefix('gio: ')})")
        else:
            _put(path)
    except (OSError, subprocess.SubprocessError) as e:
        raise TrashError(f"the trash can't be used ({getattr(e, 'strerror', None) or e})") from e
    if path.exists():
        raise TrashError("the trash can't be used (it's still there)")


def _put(path):
    trash, shown = data_dir() / "Trash", str(path)
    trash.mkdir(parents=True, exist_ok=True, mode=0o700)
    dev = path.lstat().st_dev
    if trash.stat().st_dev != dev:  # another disk has its own trash at its top, with paths from there
        top = path.parent
        while top != top.parent and top.parent.stat().st_dev == dev:
            top = top.parent
        trash, shown = top / f".Trash-{os.getuid()}", str(path.relative_to(top))
        trash.mkdir(exist_ok=True, mode=0o700)
    for d in ("files", "info"):
        (trash / d).mkdir(exist_ok=True, mode=0o700)
    n = 1
    while True:
        name = path.name if n == 1 else f"{path.name}.{n}"
        info = trash / "info" / f"{name}.trashinfo"
        n += 1
        if os.path.lexists(trash / "files" / name):
            continue
        try:
            f = info.open("x")  # the note first: it also claims the name
        except FileExistsError:
            continue
        try:
            with f:
                f.write(f"[Trash Info]\nPath={quote(shown)}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
            path.rename(trash / "files" / name)
        except OSError:
            info.unlink(missing_ok=True)
            raise
        return
