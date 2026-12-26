"""The board as the rig defines it: what every FCB1010 switch does in every bank.

Everything comes from the rig repo (rig.py, tone3000.py, qtractor_rig.py, rigs/*.json), so
GuitarMood never disagrees with the sysex on the pedal or the Qtractor session.
"""

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(os.environ.get("GUITARMOOD_RIG", Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(REPO))

import fx  # noqa: E402
import qtractor_rig as qr  # noqa: E402
import rig as fcb  # noqa: E402
import tone3000 as t3k  # noqa: E402

# Toggle ids by CC. "daw" toggles are Qtractor plugins and survive a preset load; "t3k"
# toggles are TONE3000 block switches, reset to the preset's own state by every PC on ch 1; "fx"
# toggles are rigd's effects section (fx.Pedal, D121), absolute, reset by every PC too.
TOGGLES = {
    qr.CC_WAH: ("wah", "daw"),
    qr.CC_OCTAVER: ("octaver", "daw"),
    qr.CC_HARMONY: ("harmony", "daw"),
    qr.CC_VIBE: ("vibe", "daw"),
    22: ("boost", "t3k"),
    23: ("drive", "t3k"),
    fcb.LEAD_CC: ("lead", "fx"),
    fcb.DELAY_CC: ("delay", "fx"),
    fcb.MOD_CC: ("mod", "fx"),
    qr.CC_TUNER: ("tuner", "helper"),
}
# Which TONE3000 chain block each t3k toggle switches (left chain, 0-based).
TOGGLE_BLOCK = {"boost": 0, "drive": 1}
MOD_NAMES = {"ce1": "Chorus", "ce2": "Chorus", "tri": "Chorus", "jc120": "Chorus", "flanger": "Flanger"}
SCENE_LABELS = {"rhythm": "Rhythm", "solo": "Lead", "clean": "Clean", "acoustic": "Acoustic", "crunch": "Crunch"}


@dataclass
class Switch:
    sw: int
    kind: str  # scene | song | toggle | empty
    key: str  # scene name, song PC, or toggle id
    label: str
    detail: str = ""


NAMES = Path(__file__).with_name("bank_names.json")


def display_name(title):
    """(name, tagline) GuitarMood shows for a bank titled `title` in rig.py (bank_names.json)."""
    import json
    try:
        entry = json.loads(NAMES.read_text()).get(title) or {}
    except (OSError, ValueError):
        entry = {}
    return entry.get("name", title), entry.get("tagline", "")


@dataclass
class Bank:
    number: int
    kind: str  # scenes | songs
    title: str
    subtitle: str
    switches: dict = field(default_factory=dict)  # sw -> Switch
    song: dict = field(default_factory=dict)  # the `song` block its harmony plays in (a scene bank's heavy rig, a song bank's first)
    presets: dict = field(default_factory=dict)  # scene kind -> PC

    @property
    def name(self):
        return display_name(self.title)[0]

    @property
    def tagline(self):
        return display_name(self.title)[1] or self.subtitle


def short(text, limit=48):
    """First clause of a rig label: 'MXR Micro Amp, low gain (clean solo lift)' -> 'MXR Micro Amp'."""
    text = re.split(r" \(|, | — | - ", text or "", maxsplit=1)[0].strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


YEAR = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
NOT_ARTIST = re.compile(r"BPM|\bmajor\b|\bminor\b|^~?\d")


def song_detail(name, reference):
    """What a song tile says under its name: who and when, from the preset's `reference`.
    'Crazy Train (138 BPM): Ozzy Osbourne, Blizzard of Ozz (1980, ...)' -> 'Ozzy Osbourne · 1980';
    'The rhythm tone of Images and Words (Dream Theater, 1992, ...)' -> 'Dream Theater · 1992'."""
    ref = (reference or "").strip()
    head, colon, tail = ref.partition(": ")
    paren = re.search(r"\(([^)]*)\)", head)
    if paren and not NOT_ARTIST.search(paren.group(1)):
        source = paren.group(1)
    elif colon and head.lower().startswith(name.split(" ")[0].lower()):
        source = tail
    else:
        source = head
    artist = re.split(r", | \(| / ", source, maxsplit=1)[0].strip()
    if not artist or YEAR.fullmatch(artist) or NOT_ARTIST.search(artist):
        artist = re.split(r", | \(| / ", head, maxsplit=1)[0].strip()
    year = YEAR.search(ref)
    return short(f"{artist} · {year.group(1)}" if year and year.group(1) not in artist else artist, 40)


def peek(rig, bank, live):
    """Look at another bank without playing it (D100: the setlist and ↑/↓). -> `live` (rig.snapshot())
    with that bank's switches, names and UP/DOWN, nothing in it lit as playing, and what plays, its
    sound and its pedalboard, as they are. "peek": the bank looked at, "playingBank": the pedal's."""
    if bank is None or bank == rig.bank or bank not in rig.board.banks:
        return live
    saved = (rig.bank, rig.song_sw, rig.last_sw, rig.scene)
    rig.bank, rig.song_sw, rig.last_sw, rig.scene = bank, None, None, None
    try:
        look = rig.snapshot()
    finally:
        rig.bank, rig.song_sw, rig.last_sw, rig.scene = saved
    keep = ("playing", "synced", "chain", "record", "cover", "reference", "tuning", "presses", "via",
            "expA", "expB")
    out = {**look, **{k: live[k] for k in keep if k in live}}
    out.update(peek=bank, playingBank=live["bank"],
               last=f"Looking at bank {bank} · {look['name']}: nothing changed · press a switch to play it")
    return out


def key_name(song):
    """'E natural minor (Rime ...)' -> 'E minor'; falls back to the harmony scale."""
    note = song.get("harmony_scale_note", "")
    m = re.match(r"([A-G][#b]?) (?:natural )?(major|minor|dorian|mixolydian|phrygian)", note, re.I)
    if m:
        return f"{m.group(1)} {m.group(2).lower()}"
    return song.get("harmony_scale", "").replace("Major", "major").replace("Minor", "minor")


class Board:
    def __init__(self):
        self.rigs = {r["pc"]: r for r in t3k.load_rigs()}
        self.settings = qr.song_settings()  # heavy PC -> (solo echo ms, harmony scale)
        self.vibe = qr.vibe_settings()  # per-song DAW settings (the pedalboard's knobs)
        self.fx = fx.pedal_presets(self.rigs.values())  # what fx.Pedal follows
        self.banks = {}
        self.song_pc = {}  # song PC -> (bank, sw)
        self.heavy_pc = {}  # scene bank heavy PC -> bank
        for bank in fcb.BANKS_IN_USE:
            self.banks[bank] = self._scene_bank(bank) if bank in fcb.SCENE_BANKS else self._song_bank(bank)
        # The session starts on the heavy instance's first preset (qtractor_rig.tone3000_state):
        # Maiden Heavy, in a scene bank or (since D41) a song bank.
        start_pc = next((r["pc"] for r in t3k.load_rigs() if r.get("scene") == "heavy"), None)
        self.start_pc = start_pc
        self.start_bank = (min(fcb.SCENE_BANKS) if fcb.SCENE_BANKS
                           else self.song_pc.get(start_pc, (min(self.banks), None))[0])
        self._layout = None  # the FCB layout, built on first use

    def _toggle_switches(self, bank, song=None):
        out = {}
        for sw, cc, name in fcb.toggles(bank):
            out[sw] = self._toggle(sw, cc, song)
        return out

    def _toggle(self, sw, cc, song=None, name=None):
        tid, _ = TOGGLES[cc]
        label = name or {"wah": "Wah", "octaver": "Octaver", "harmony": "Harmony", "mod": "Chorus", "vibe": "Vibe", "boost": "Boost",
                         "drive": "Drive", "delay": "Delay", "lead": "Lead", "tuner": "Tuner"}[tid]
        detail = {"wah": "EXP A sweeps it", "octaver": "an octave down", "mod": "the song's own", "vibe": "Uni-Vibe · the song's rate",
                  "lead": "the solo: louder, mids", "tuner": "mutes the rig"}.get(tid, "")
        if tid == "harmony" and song:
            detail = f"a 3rd above · {key_name(song)}"
        return Switch(sw, "toggle", tid, label, detail)

    def switches(self, bank, pc=None):
        """The bank's switches as they are while song `pc` plays: its own effects on SW6-10 (rig.SONG_TOGGLES),
        and what its `fx` calls them and says about them."""
        b = self.banks[bank]
        if self.song_pc.get(pc, (None,))[0] != bank:
            return b.switches
        rig, out = self.rigs[pc], dict(b.switches)
        for sw, cc, name in fcb.song_toggles(bank, pc):
            own = (pc, sw) in fcb.SONG_TOGGLES
            s = out[sw] = self._toggle(sw, cc, rig.get("song") or b.song, short(name) if own else None)
            section = rig.get("fx")
            if section and s.key in ("delay", "mod", "lead"):
                rhythm, lead = fx.scenes(section)
                if s.key == "mod":
                    if "mod" in section:
                        s.label = short(name) if own else MOD_NAMES.get(rhythm["mod.mode"], "Chorus")
                        s.detail = f"{rhythm['mod.rate_hz']:g} Hz"
                    else:
                        s.detail = "not on this record"
                elif s.key == "delay":
                    s.detail = f"{fx.times_ms(rhythm)[0]:g} ms" if "delay" in section else "not on this record"
                else:
                    s.detail = f"{lead['level.db']:+g} dB" + (" · its pedal" if self.fx[pc]["boost"] else "") + \
                        (" · delay" if lead["delay.on"] else "")
        return out

    def _scene_bank(self, bank):
        p = fcb.SCENE_BANKS[bank]
        heavy = self.rigs[p["heavy"][0]]
        song = heavy.get("song", {})
        title = fcb.BANK_NAMES.get(bank, short(heavy["name"]))
        subtitle = f"Brave New World tone · {song.get('reference', '')}".strip(" ·")
        b = Bank(bank, "scenes", title, subtitle, song=song, presets={k: v[0] for k, v in p.items()})
        details = {"rhythm": "both guitars · unity", "solo": "amps pushed · +2 dB",
                   "clean": short(self.rigs[p["clean"][0]]["name"]), "acoustic": short(self.rigs[p["acoustic"][0]]["name"]),
                   "crunch": "volume rolled back"}
        for sw, scene in enumerate(fcb.SCENE_SWITCHES, 1):
            b.switches[sw] = Switch(sw, "scene", scene, SCENE_LABELS[scene], details[scene])
        b.switches.update(self._toggle_switches(bank, song))
        self.heavy_pc[p["heavy"][0]] = bank
        return b

    def _song_bank(self, bank):
        songs = [(sw, pc, name) for b, sw, pc, name in fcb.SONGS if b == bank]
        b = Bank(bank, "songs", fcb.BANK_NAMES.get(bank, f"Songs {bank}"), " · ".join(n for _, _, n in songs))
        for sw in range(1, 6):
            hit = next(((pc, name) for s, pc, name in songs if s == sw), None)
            if hit:
                pc, name = hit
                b.switches[sw] = Switch(sw, "song", str(pc), name, song_detail(name, self.rigs[pc].get("reference", "")))
                self.song_pc[pc] = (bank, sw)
            else:
                b.switches[sw] = Switch(sw, "empty", "", "—")
        song = next((self.rigs[pc]["song"] for _, pc, _ in songs if "song" in self.rigs.get(pc, {})), None)
        b.song = song or {}
        b.switches.update(self._toggle_switches(bank, song))  # a song with a `song` block: SW7 HARMONY's key
        return b

    def index(self):
        """Every scene and song on the board, for GuitarMood's search: where it is and what it is."""
        from . import covers
        out = []
        for n, bank in sorted(self.banks.items()):
            for sw in range(1, 6):
                s = bank.switches.get(sw)
                if s is None or s.kind not in ("song", "scene"):
                    continue
                if s.kind == "song":
                    rig = self.rigs.get(int(s.key), {})
                else:
                    kind = {"clean": "clean", "acoustic": "acoustic"}.get(s.key, "heavy")
                    rig = self.rigs.get(bank.presets.get(kind), {})
                rec = covers.albums().get(rig.get("name", ""), {})
                out.append({"bank": n, "sw": sw, "label": s.label, "detail": s.detail, "kind": s.kind,
                            "bankName": bank.name, "preset": rig.get("name", ""),
                            "artist": rec.get("artist", ""), "album": rec.get("album", ""), "year": rec.get("year", ""),
                            "cover": covers.uri_for(rig.get("name", "")),
                            "text": " ".join(str(x) for x in (s.label, s.detail, bank.name, bank.title, rig.get("name", ""),
                                                              rec.get("artist", ""), rec.get("album", ""), rec.get("year", ""),
                                                              rig.get("reference", ""))).lower()})
        try:  # the songs the board plays (rigs/songs.csv, D100): found by song, with how to play them
            recipes = fcb.recipes()
        except (OSError, ValueError, KeyError):
            recipes = []
        for r in recipes:
            bank = self.banks.get(r["bank"])
            if bank is None:
                continue
            rig = self.rigs.get(r["pc"], {})
            rec = covers.albums().get(rig.get("name", ""), {})
            s = bank.switches.get(r["switch"])
            out.append({"bank": r["bank"], "sw": r["switch"], "label": r["song"], "detail": r["tip"], "kind": "recipe",
                        "bankName": bank.name, "preset": rig.get("name", r["preset"]),
                        "artist": r["artist"] or rec.get("artist", ""), "album": rec.get("album", ""),
                        "year": rec.get("year", ""), "cover": covers.uri_for(rig.get("name", "")),
                        "tip": r["tip"], "on": s.label if s else r["preset"],
                        "text": " ".join(str(x) for x in (r["song"], r["artist"], r["preset"], bank.name, r["tip"],
                                                          rec.get("album", ""))).lower()})
        return out

    def messages(self, bank, sw, pc=None):
        """What a stomp on that switch reaches the rig as while song `pc` plays, from the same layout the
        router maps (rig.layout): the pedal's own messages, then each preset's DAW settings. An
        effects-section switch is ("fx", job): RigState.resolve makes it the CC. Empty for an unused switch."""
        if sw > 5 and (pc, sw) in fcb.SONG_TOGGLES and self.song_pc.get(pc, (None,))[0] == bank:
            return fcb.press_messages(fcb.SONG_TOGGLES[pc, sw][0])
        if self._layout is None:
            self._layout = {(b, s): list(m) for b, s, m in fcb.layout()}
        return list(self._layout.get((bank, sw), []))

    def block_default(self, pc, toggle):
        """The preset's own on/off state for the block a t3k toggle switches (None = empty slot)."""
        rig = self.rigs.get(pc)
        if rig is None or toggle not in TOGGLE_BLOCK:
            return None
        left = rig.get("left", [])
        i = TOGGLE_BLOCK[toggle]
        if i >= len(left) or left[i].get("type") == "insert":
            return None
        return bool(left[i].get("enabled", True))

    def block_label(self, pc, toggle):
        rig = self.rigs.get(pc)
        if rig is None or toggle not in TOGGLE_BLOCK:
            return ""
        left = rig.get("left", [])
        i = TOGGLE_BLOCK[toggle]
        return short(left[i].get("label", ""), 40) if i < len(left) and left[i].get("type") != "insert" else "empty slot"

    def clean_kind(self, pc):
        return self.rigs.get(pc, {}).get("scene")
