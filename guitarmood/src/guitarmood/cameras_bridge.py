"""The CAMERAS panel's backend (QML context property `cameras`): the Angles of a Take (angles.json,
angles.py), edited in the UI. USB cameras are found for you; a phone gets the SRT address to type
into Moblin. While the panel is open, each Angle shows a frame every few seconds, framed as the
Short shows it (rotate, 9:16 crop). Saving writes angles.json and has Practice reload it.
"""

import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import angles  # noqa: E402
import practice  # noqa: E402

THUMBS = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "guitarmood/cameras"
FIRST_PORT = 9001


def config_path():
    return practice.SECTION.with_name("angles.json")


def plain_why(why):
    """Why there's no picture, in words the owner can act on (ffmpeg's own line is for a log)."""
    if "already in use" in why:
        return "another app is using this phone's port: close it, or remove this camera and add it again"
    if any(w in why for w in ("error", "invalid", "input/output", "conversion failed", "could not")):
        return "no picture: reconnect it, then wait a few seconds"
    return why


class Cameras(QObject):
    changed = Signal()
    _thumb = Signal(str, bool, str)
    _found = Signal(object, object)

    def __init__(self, reload_practice=None, every=3.0):
        super().__init__()
        self.reload_practice = reload_practice or (lambda: None)
        self.every = every
        self._specs, self._status = self._load(), {}
        self._devices, self._lan, self._message, self._dirty = [], [], "", False
        self._open, self._closed = threading.Event(), threading.Event()
        self._thumb.connect(self._on_thumb)
        self._found.connect(self._on_found)

    @staticmethod
    def _load():
        import json
        try:
            return json.loads(config_path().read_text())
        except (OSError, ValueError):
            return []

    # ---------------------------------------------------------------- the model
    @Property("QVariantMap", notify=changed)
    def state(self):
        rows = []
        for s in self._specs:
            st = self._status.get(s.get("name"), {})
            rows.append({**s, "role": angles.role_of(s), "rotate": int(s.get("rotate") or 0), "crop": s.get("crop") or "center",
                         "url": angles.srt_url(s["port"], (self._lan or [None])[0]) if s.get("kind") == "srt" and s.get("port") else "",
                         "thumb": st.get("thumb", ""), "ok": st.get("ok", False), "why": st.get("why", "checking…")})
        used = {s.get("device") for s in self._specs}
        return {"angles": rows, "devices": [d for d in self._devices if d["device"] not in used], "lan": self._lan,
                "dirty": self._dirty, "message": self._message}

    def _changed(self, dirty=None, message=None):
        if dirty is not None:
            self._dirty = dirty
        if message is not None:
            self._message = message
        self.changed.emit()

    # ---------------------------------------------------------------- open / close: the thumbnails
    @Slot()
    def open(self):
        if self._open.is_set():
            return
        self._specs, self._dirty = self._load(), False
        self._open.set()
        self._closed.clear()
        threading.Thread(target=self._discover, daemon=True, name="cameras-find").start()
        threading.Thread(target=self._thumbs, daemon=True, name="cameras-thumbs").start()
        self._changed(message="")

    @Slot()
    def close(self):
        self._open.clear()
        self._closed.set()

    def _discover(self):
        try:
            found = angles.devices()
        except Exception:  # noqa: BLE001 - no cameras listed, the phones still work
            found = []
        self._found.emit(found, angles.lan_addresses())

    def _on_found(self, found, lan):
        self._devices, self._lan = found, lan
        self._changed()

    def _thumbs(self):
        while self._open.is_set():
            shots = [threading.Thread(target=self._shoot, args=(s,), daemon=True) for s in list(self._specs)]
            for t in shots:  # every camera at once: a silent phone doesn't hold up the others
                t.start()
            for t in shots:
                t.join()
            self._closed.wait(self.every)

    def _shoot(self, spec):
        name = spec.get("name") or "angle"
        try:
            ok, why = angles.snapshot(spec, THUMBS / f"{name}.jpg", timeout=3.0)
        except Exception as e:  # noqa: BLE001 - shown on the card
            ok, why = False, str(e)[-160:]
        if self._open.is_set():
            self._thumb.emit(name, ok, plain_why(why))

    def _on_thumb(self, name, ok, why):
        out = THUMBS / f"{name}.jpg"
        thumb = f"file://{out}?{time.time():.0f}" if ok and out.exists() else self._status.get(name, {}).get("thumb", "")
        self._status[name] = {"ok": ok, "why": why, "thumb": thumb}
        self.changed.emit()

    # ---------------------------------------------------------------- editing
    def _unique(self, base):
        names = {s.get("name") for s in self._specs}
        if base not in names:
            return base
        n = 2
        while f"{base}-{n}" in names:
            n += 1
        return f"{base}-{n}"

    @Slot()
    def addPhone(self):
        roles = [angles.role_of(s) for s in self._specs]
        role = next((r for r in ("fretboard", "picking") if r not in roles), "picking")
        ports = {int(s["port"]) for s in self._specs if s.get("port")}
        port = next(p for p in range(FIRST_PORT, FIRST_PORT + 100) if p not in ports)
        self._specs.append({"name": self._unique(role), "kind": "srt", "port": port, "role": role})
        self._changed(dirty=True, message=f"In Moblin on the phone: Settings → Streams → URL {angles.srt_url(port, (self._lan or [None])[0])}")

    @Slot(str)
    def addUsb(self, device):
        d = next((x for x in self._devices if x["device"] == device), None)
        if d is None:
            return
        size, _, fps = (next((m for m in d["modes"] if m.startswith("1920x1080")), d["modes"][0])).partition("@")
        spec = {"name": self._unique("wide"), "kind": "v4l2", "device": device, "size": size, "fps": int(fps or 30), "role": "wide"}
        if d.get("audio"):
            spec["audio"] = d["audio"]
        self._specs.append(spec)
        self._changed(dirty=True, message=f"{d['label']} added" + ("" if d.get("audio") else ": it has no microphone, so it syncs less exactly"))

    @Slot(int, str, "QVariant")
    def setField(self, i, key, value):
        if not 0 <= i < len(self._specs) or key not in ("name", "role", "rotate", "crop", "port"):
            return
        old = self._specs[i].get("name")
        self._specs[i] = {**self._specs[i], key: value}
        if key == "name" and old in self._status:
            self._status[str(value)] = self._status.pop(old)
        self._changed(dirty=True)

    @Slot(int)
    def turn(self, i):
        if 0 <= i < len(self._specs):
            self.setField(i, "rotate", (int(self._specs[i].get("rotate") or 0) + 90) % 360)

    @Slot(int)
    def remove(self, i):
        if 0 <= i < len(self._specs):
            self._specs.pop(i)
            self._changed(dirty=True)

    @Slot(result=bool)
    def save(self):
        try:
            self._specs = angles.save(config_path(), self._specs)
        except (ValueError, OSError) as e:
            self._changed(message=f"Not saved: {e}")
            return False
        self.reload_practice()
        self._changed(dirty=False, message=f"Saved {len(self._specs)} camera{'s' if len(self._specs) != 1 else ''}: the next Take records "
                                           + (", ".join(s["name"] for s in self._specs) or "audio only"))
        return True
