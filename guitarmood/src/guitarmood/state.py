"""What the rig is doing right now, rebuilt from the FCB1010's MIDI.

The FCB only ever sends fixed messages (a toggle switch sends CC 127 on every press), so the
state follows the rig's own rules:
  - DAW toggles (wah, octaver, harmony, chorus, vibe) flip on every press and survive preset loads.
  - TONE3000 block toggles (boost, drive, delay, lead) flip too, but every Program Change on
    channel 1 reloads the preset and puts the block back to the preset's saved state.
  - The effects section's switches (lead, delay, mod) are absolute CCs on channel 12 (fx.Pedal, D121);
    every Program Change puts them back to the preset's own.
  - A song change sends the DAW toggles off (rig.extras: qtractor_rig.EFFECT_STATE).
  - The scene is decided by the CC 81 that ends every scene switch's burst
    (PC ch1, PC ch2, PC ch3, CC 80, CC 81): CC 81 > 63 = the clean instance, which plays
    whatever PC ch 2 loaded (clean or acoustic); otherwise CC 80 picks rhythm/solo/crunch.
  - SW10 (CC 28) toggles the tuner; GuitarMood runs the helper, so this is the real state.
The FCB's UP/DOWN pedals send nothing, so the bank shown is the one the last press came from.

The screen follows the pedal (experiments D99): the bank of the last press is the pedal's mode. Bank 9
(practice.py's SHORTS_BANK) is LEARN, so the board turns into the practice stage; a film bank, once the
router has one, is FILM; any preset bank is PLAY. The foot strip shows each switch's job in that mode,
read from the same tables the router plays (rig.py's layout, practice.py's SWITCHES), never typed here.
"""

import re
import time

from . import covers, gear, turns
from .board import TOGGLES, Board, fcb, fx, key_name, qr, short, t3k

LINE = re.compile(r"(Program change|Control change)\s+(\d+), (?:program (\d+)|controller (\d+), value (\d+))")


def parse(line):
    """One aseqdump line -> ("pc", ch, program) | ("cc", ch, cc, value) | None."""
    m = LINE.search(line)
    if not m:
        return None
    if m.group(1) == "Program change":
        return ("pc", int(m.group(2)), int(m.group(3)))
    return ("cc", int(m.group(2)), int(m.group(4)), int(m.group(5)))


def short_label(text):
    """A block label for the chain strip: its first clause, at most 26 characters."""
    return short(text, 26)


def volume_readout(db):
    """EXP B's readout: the Volume stage's gain, e.g. "-6.0 dB" (None = mute)."""
    return "mute" if db is None else f"{db:+.1f} dB"


# ---------------------------------------------------------------- the pedal's modes (D99)
PLAY, LEARN, FILM = "play", "learn", "film"
GIG = "gig"  # D110: LEARN's bank while GIG is on screen or a song plays (practice_ctx["gig"], the router's hook)

# A practice or film switch's job, in the owner's words: (on the switch, under it). The router's tables
# name the jobs (practice.py SWITCHES); a job missing here still shows, as its own name.
JOB_WORDS = {
    "practice": ("▶ ■", "start / stop the loop"), "slower": ("− 5 %", "slower"), "faster": ("+ 5 %", "faster"),
    "record": ("TAKE", "record it, then keep"), "discard": ("NEXT", "next Section · or discard a Take"),
    "drill": ("DRILL", "the weakest bars"), "whole": ("WHOLE", "the whole Section"), "next": ("NEXT", "next Section"),
    "plan": ("TODAY", "today's plan"), "start": ("START", "film 3 Takes"), "stop": ("STOP", "stop"),
    "retake": ("RETAKE", "again, this one goes"), "hear": ("HEAR LAST", "the last Take"), "keep": ("KEEP", "stop and keep"),
    "next_section": ("NEXT", "next Section"),
    # LEARN (bank 9) and FILM (bank 8) since D100: practice.py SWITCHES / FILM_SWITCHES
    "play": ("▶ ■", "play / stop the loop"), "drill-cycle": ("DRILL", "weak spots → chain → whole"),
    "film-go": ("START", "arm, then film 3 Takes"), "hear-last": ("HEAR LAST", "the last Take"),
    "film-next": ("NEXT", "next Section"),
}
DRILL_NEXT = {"whole": ("DRILL", "the weak spots"), "drill": ("CHAIN", "from the last bar back"),
              "chain": ("WHOLE", "the whole Section")}  # LEARN SW4: what the next press does (practice.drill_mode)
FILMING = ("starting", "recording", "scoring", "between", "deciding")  # filming.Session states mid-session


def film_bank():
    """The film bank's number, once the router has one (the audit's bank 8 FILM), else None."""
    pm = qr.fcb_router.practice_mod
    for mod in (qr.fcb_router, pm):
        if (b := getattr(mod, "FILM_BANK", None)) is not None:
            return b
    return None


def pedal_jobs(bank):
    """{sw: job} the router gives a practice or film bank's SW1-5 (its own table), or None (a preset bank)."""
    pm = qr.fcb_router.practice_mod
    if bank == pm.SHORTS_BANK:
        return dict(pm.SWITCHES)
    if bank is not None and bank == film_bank():
        for mod in (qr.fcb_router, pm):
            if table := getattr(mod, "FILM_SWITCHES", None):
                return dict(table)
    return None


def job_words(job, ctx=None):
    """(label, what it does) for a practice/film job, with the run's context: while TODAY'S PLAN runs,
    SW1 pauses it and SW5 is its next step (practice.py); a Take waiting turns SW4/SW5 into keep/discard."""
    ctx = ctx or {}
    plan = ctx.get("plan")
    if job == "play" and plan == "ready" and not ctx.get("playing"):  # the day's first SW1 starts the plan (D100)
        return "▶ TODAY", "today's plan"
    if job == "play":
        job = "practice"
    if job == "next" and plan == "running":
        return "NEXT STEP", "today's plan"
    if job == "drill-cycle":
        return DRILL_NEXT.get(ctx.get("drill") or "whole", DRILL_NEXT["whole"])
    if job == "film-go" and (ctx.get("film") in FILMING or ctx.get("recording")):
        return "■ STOP", "stop filming"
    if job == "film-go" and ctx.get("film") == "armed":
        return "● ROLL", "film 3 Takes"
    if job == "practice" and plan == "running":
        return "PAUSE", "today's plan"
    if job == "practice" and plan == "paused":
        return "RESUME", "today's plan"
    if job == "practice" and ctx.get("playing"):
        return "■ STOP", "the loop"
    if job == "discard" and ctx.get("take"):
        return "DISCARD", "the Take"
    if job == "record" and ctx.get("take"):
        return "KEEP", "the Take"
    if job == "discard" and plan == "running":
        return "NEXT STEP", "today's plan"
    label, detail = JOB_WORDS.get(job, (job.replace("_", " ").upper(), ""))
    return label, detail


def clean_run(passes, need, trainer=False):
    """Clean passes in a row at the last pass's speed and loop, as Practice counts them for the trainer
    (practice.py: CLEAN_RUN in a row steps the speed up and the count starts again)."""
    if not passes:
        return 0
    last, n = passes[-1], 0
    for p in reversed(passes):
        if not p.get("clean") or p.get("speed") != last.get("speed") or p.get("loop") != last.get("loop"):
            break
        n += 1
    if n and trainer:
        return (n - 1) % need + 1
    return min(n, need)


def learn_view(shorts):
    """LEARN's practice stage (D99): the few numbers the owner needs mid-song, read from 2 m, from the
    SHORTS map (practice.coach_status and plan_status): the Section, speed, loop, the last score, the
    clean passes in a row toward the next step, the plan's step, and each bar's missed notes."""
    shorts = shorts or {}
    co = shorts.get("coach") or {}
    passes = co.get("passes") or []
    last = passes[-1] if passes else None
    bars = co.get("bars") or []
    loop = co.get("loop")
    need = int(co.get("clean_run") or 3)
    weak = co.get("weak") or {}
    ranked = {b["bar"]: b for b in weak.get("bars") or [] if b.get("ready")}
    heat = []
    for i in range(len(bars)):
        if ranked:
            heat.append(round(ranked[i]["miss"], 3) if i in ranked else -1)
        elif last and len(last.get("bars") or []) == len(bars) and last["bars"][i].get("hit") is not None:
            heat.append(round(1 - last["bars"][i]["hit"], 3))
        else:
            heat.append(-1)
    if loop and len(loop) == 2:
        where = f"bar {loop[0] + 1}" if loop[0] == loop[1] else f"bars {loop[0] + 1}–{loop[1] + 1}"
    else:
        where = "whole Section"
    pst = shorts.get("plan") or {}
    steps = (pst.get("plan") or {}).get("steps") or []
    going = pst.get("state") in ("running", "paused")
    step = steps[pst["step"]] if going and 0 <= (pst.get("step") or 0) < len(steps) else {}
    speed = co.get("speed")
    return {
        "name": shorts.get("name") or "", "hear": shorts.get("hear") or "song",
        "speed": round(speed * 100) if speed else None,
        "loop": [int(x) for x in loop] if loop else None, "where": where, "bars": len(bars), "heat": heat,
        "score": round(last["score"]) if last and last.get("score") is not None else None,
        "clean": bool(last and last.get("clean")),
        "scoreSpeed": round(last["speed"] * 100) if last and last.get("speed") else None,
        "best": (last or {}).get("best") or "",
        "cleanRun": clean_run(passes, need, bool(co.get("trainer"))), "cleanNeed": need, "trainer": bool(co.get("trainer")),
        "passes": len(passes),
        "plan": pst.get("state") or "", "step": ("● REC · " if step.get("mock") else "") + step.get("title", ""),
        "rec": bool(step.get("mock")),  # TODAY'S PLAN's MOCK TAKE: under the Take's rule, the REC light on (D104)
        "stepNo": (pst.get("step") or 0) + 1 if going else 0, "steps": len(steps),
        "endsAt": pst.get("ends_at"), "leftS": pst.get("left_s"), "counting": bool(pst.get("counting")),
        "said": shorts.get("text") or "",
    }


SCENE_BY_DRIVE = {drive: name for name, (drive, select, kind) in t3k.SCENES.items() if not select and name != "rhythm"}


class RigState:
    def __init__(self, board: Board):
        self.board = board
        self.bank = board.start_bank
        start = board.banks[self.bank]
        self.heavy_pc = start.presets.get("heavy", board.start_pc)
        self.clean_pc = start.presets.get("clean")
        self.harmony_pc = start.presets.get("harmony")
        self.drive, self.select = t3k.SCENES["rhythm"][0], 0
        self.scene = "rhythm" if start.kind == "scenes" else None
        self.song_sw = None
        self.daw = {"wah": False, "octaver": False, "harmony": False, "vibe": False}
        self.fx = fx.Pedal(board.fx)  # LEAD, DELAY and the modulation, as rigd has them (D121)
        self.fx.follow([("pc", 0, self.heavy_pc)])
        self.flips = {}  # t3k toggle -> presses since the last preset load
        self.t3k_known = True
        self.tuning = False
        self.exp = {qr.CC_WAH_SWEEP: None, fcb.VOLUME_CC: None}  # EXP A, EXP B: unknown until moved
        self.volume_db = qr.fcb_router.volume_db(qr.fcb_router.VOLUME_NOMINAL_CC)  # the Volume stage, as the session starts
        self.last = "Session start: " + start.title
        self.last_sw = None
        self.synced = True
        self.presses = 0
        self.via = "pedal"  # or "screen": the FCB's own display doesn't follow screen presses
        self.last_at = time.monotonic()
        self.guitar = qr.guitars.active()  # the plugged-in guitar (the Bridge updates it on a pick)
        # the whammy (D39), as the router last reported it; on/off follows the guitar's EXP A job
        self.whammy = {"armed": True, "st": 0.0, "dive": None, "raw": None}
        self.pedal_bank = None  # the bank of the last press (pedal or screen): the pedal's mode (D99)
        self.job_sw = None      # the practice/film switch last pressed (its cell flashes)
        self.practice_ctx = {}  # what changes a practice switch's job right now (job_words): the Bridge sets it
        self.games_jobs = None  # the mini-games' table while their page is up (D111): LEARN's SW1-5 play it
        self.games_words = {}   # and each job's words right now (minigames_bridge)

    # ---------------------------------------------------------------- input
    def feed(self, event):
        """Apply one MIDI event. Returns an action for the helper side, or None:
        ("song", heavy_pc) on a scene bank's heavy PC, ("tuner", on) on SW10."""
        if event[0] == "addr":  # the router's decoded address: the bank, exactly (UP/DOWN send nothing)
            _, bank, sw = event
            self.pedal_bank = bank
            self.job_sw = sw if sw <= 5 and pedal_jobs(bank) is not None else None
            if bank in self.board.banks:
                self.bank = bank
            elif pedal_jobs(bank) is not None:  # practice.py: the board stays on the preset's bank (its top row plays)
                self.last_sw = None
            else:
                self.last, self.last_sw = f"Bank {bank} SW{sw}: nothing on it in the layout", None
            return None
        if event[0] == "fx":  # a layout burst not resolved yet (rig.press_messages): the press it is now
            for e in self.fx.press(event[1]):
                self.feed(e)
            return None
        if event[0] == "shorts":  # the router's Practice status: ("shorts", text); display-only: ("shorts", "press", action)
            self.presses += 1
            if len(event) == 2:
                self.last = event[1]
            else:
                label, detail = job_words(event[2], self.practice_ctx)
                self.last = f"Bank {self.pedal_bank} SW{self.job_sw or '?'}: {detail or label}"
            return None
        if event[0] == "volume":  # the router's volume status: (raw pedal, the stage's dB or None) (D51)
            _, raw, db = event
            self.exp[fcb.VOLUME_CC], self.volume_db = raw / 127, db
            return None
        if event[0] == "c14":  # the 14-bit gain itself: the status that comes with it is what's shown
            return None
        if event[0] == "whammy":  # the router's whammy status: (mode, armed, st, dive, raw)
            _, mode, armed, st, dive, raw = event
            if armed != self.whammy["armed"] and self.whammy_mode:
                self.presses += 1
                self.last_sw = self._switch_for("wah")
                self.last = f"Whammy {'armed' if armed else 'off'}"
            self.whammy.update(armed=armed, st=st, dive=dive, raw=raw)
            return None
        kind, ch, *rest = event
        if kind in ("pc", "cc"):
            self.fx.follow([event])
        self.last_at = time.monotonic()
        if kind == "pb":  # the whammy's pitch (14-bit), when no status came with it
            if ch == 0:
                self.whammy["st"] = round(qr.whammy.st_from_pitchbend(rest[0]), 2)
            return None
        if kind == "pc":
            (program,) = rest
            if ch == 0:
                return self._heavy_pc(program)
            if ch == 1:
                self.clean_pc = program
            elif ch == 2:
                self.harmony_pc = program
            return None
        cc, value = rest
        if ch == fx.CHANNEL:
            for tid in fx.SWITCHES:
                if ("cc", ch, cc, value) in fx.switch_messages(tid, value >= 64):
                    self.presses += 1
                    self.last_sw = self._switch_for(tid)
                    self.last = f"{self._label(tid)} {'on' if value >= 64 else 'off'}"
            return None
        if ch != 0:
            return None
        if tid := next((t for t, c in qr.EFFECT_STATE.items() if c == cc), None):  # a song change's absolute state
            self.daw[tid] = value > 63
            return None
        if cc == fx.Pedal.BOOST_CC and self._switch_for("boost") is None:  # LEAD's own pedal: LEAD speaks for it
            self.flips["boost"] = self.flips.get("boost", 0) + 1
            return None
        if cc == fcb.VOLUME_CC:  # a tapered 7-bit CC (display-only logs): the pedal's travel and the dB
            self.volume_db = qr.fcb_router.volume_db(value)
            self.exp[cc] = qr.fcb_router.volume_travel(value)
            return None
        if cc in self.exp:
            self.exp[cc] = value / 127
            return None
        if cc == t3k.SCENE_DRIVE_CC:
            self.drive = value
            return None
        if cc == t3k.SCENE_SELECT_CC:
            self.select = value
            self._settle_scene()
            return None
        if cc == qr.CC_WAH and self.whammy_mode:  # SW6 arms the whammy: the router reports it
            return None
        if cc in TOGGLES and value >= 64:
            tid, where = TOGGLES[cc]
            self.presses += 1
            self.last_sw = self._switch_for(tid)
            if where == "daw":
                self.daw[tid] = not self.daw[tid]
                self.last = f"{self._label(tid)} {'on' if self.daw[tid] else 'off'}"
            elif where == "t3k":
                self.flips[tid] = self.flips.get(tid, 0) + 1
                self.last = f"{self._label(tid)} {'on' if self.toggle_on(tid) else 'off'}"
            else:
                self.tuning = not self.tuning
                self.last = "Tuner on: rig muted" if self.tuning else "Tuner off: playing"
                return ("tuner", self.tuning)
        return None

    def _heavy_pc(self, program):
        self.heavy_pc = program
        self.flips.clear()
        self.t3k_known = True
        self.synced = True
        self.presses += 1
        if program in self.board.song_pc:
            self.bank, self.song_sw = self.board.song_pc[program]
            self.scene = None
            self.last_sw = self.song_sw
            self.last = f"Song: {self.board.banks[self.bank].switches[self.song_sw].label}"
            # a song with per-song settings (Maiden since D41): its solo echo time and harmony scale
            return ("song", program) if program in self.board.settings else None
        if program in self.board.heavy_pc:
            self.bank = self.board.heavy_pc[program]
            self.song_sw = None
            return ("song", program)
        return None

    def _settle_scene(self):
        bank = self.board.banks[self.bank]
        if bank.kind != "scenes":
            return
        if self.select > 63:
            self.scene = "acoustic" if self.board.clean_kind(self.clean_pc) == "acoustic" else "clean"
        else:
            self.scene = SCENE_BY_DRIVE.get(self.drive, "rhythm")
        self.presses += 1
        self.synced = True
        self.last_sw = next(sw for sw, s in bank.switches.items() if s.key == self.scene)
        self.last = f"{bank.switches[self.last_sw].label}"

    SCENE_PRESET = {"rhythm": "heavy", "solo": "heavy", "crunch": "heavy", "clean": "clean", "acoustic": "acoustic"}

    def _cover_of(self, bank, s):
        """The album cover (file URI) of the preset a song or scene switch plays, or ""."""
        if s.kind == "song":
            pc = int(s.key)
        elif s.kind == "scene":
            pc = bank.presets.get(self.SCENE_PRESET.get(s.key, "heavy"))
        else:
            return ""
        rig = self.board.rigs.get(pc)
        return covers.uri_for(rig["name"]) if rig else ""

    def _bank_cover(self, bank):
        """A bank's cover for the setlist: its first switch that has one."""
        return next((c for sw in range(1, 6) if (s := bank.switches.get(sw)) and (c := self._cover_of(bank, s))), "")

    def _playing_cover(self):
        if not self.synced:
            return ""
        rig = self.board.rigs.get(self.clean_pc if self.select > 63 else self.heavy_pc)
        return covers.uri_for(rig["name"]) if rig else ""

    def _reference(self):
        """The record the playing preset is after: its `reference`, first clause."""
        pc = self.clean_pc if self.select > 63 else self.heavy_pc
        if not self.synced:
            return ""
        return short((self.board.rigs.get(pc) or {}).get("reference", ""), 90)

    # ---------------------------------------------------------------- queries
    @property
    def mode(self):
        """The pedal's mode (D99): LEARN in the practice bank, FILM in the film bank, else PLAY."""
        if self.pedal_bank is not None and self.pedal_bank == qr.fcb_router.practice_mod.SHORTS_BANK:
            return GIG if self.practice_ctx.get("gig") else LEARN
        if self.pedal_bank is not None and self.pedal_bank == film_bank():
            return FILM
        return PLAY

    def went_to(self, bank):
        """A switch pressed on screen: its bank is where the owner is now (a preset bank = PLAY)."""
        self.pedal_bank = bank
        self.job_sw = None

    @property
    def whammy_mode(self):
        """EXP A + SW6 are the whammy (the guitar has no tremolo), not the wah."""
        return qr.guitars.exp_a(self.guitar) == "whammy"

    def whammy_dive(self):
        """The heel's dive on the preset playing now (semitones)."""
        if self.whammy["dive"] is not None:
            return self.whammy["dive"]
        pc = self.clean_pc if self.select > 63 else self.heavy_pc
        rig = self.board.rigs.get(pc)
        return qr.whammy.dive_st(rig) if rig else qr.whammy.DIVE_ST

    def whammy_readout(self):
        st = self.whammy["st"] or 0.0
        return "rest" if abs(st) < 0.005 else f"{st:+.1f} st"

    def toggle_on(self, tid):
        """True/False, or None when the rig doesn't know (adopted session, empty block)."""
        if tid in self.daw:
            return self.daw[tid]
        if tid == "tuner":
            return self.tuning
        if tid in self.fx.on:
            return self.fx.on[tid] if self.synced or self.fx.adopted else None
        if not self.t3k_known:
            return None
        odd = self.flips.get(tid, 0) % 2 == 1
        default = self.board.block_default(self.heavy_pc, tid)
        return None if default is None else default ^ odd

    def row(self):
        """The bank's switches as they are for the song playing (Board.switches)."""
        return self.board.switches(self.bank, self.heavy_pc)

    def resolve(self, events):
        """A switch's messages with its effects-section job as the CC it is now; the state follows when
        the messages are fed."""
        return [m for e in events for m in (self.fx.press(e[1]) if e[0] == "fx" else [e])]

    def fx_state(self):
        """{"lead", "delay", "mod"} as they play now, or None when the board doesn't know (a joined rig)."""
        return dict(self.fx.on) if self.toggle_on("lead") is not None else None

    def _switch_for(self, tid):
        return next((sw for sw, s in self.row().items() if s.key == tid), None)

    def _label(self, tid):
        sw = self._switch_for(tid)
        return self.row()[sw].label if sw else tid.title()

    def adopt(self, daw):
        """A rig that was already running: take the DAW toggles from its saved session and
        mark what only a fresh press can tell (bank, scene, TONE3000 blocks) as unknown."""
        self.daw.update({k: v for k, v in daw.items() if k in self.daw})
        section = daw.get("fx") or []  # rigd says which preset and which scene (state.json)
        self.fx.follow(section)
        self.fx.adopted = bool(section)
        self.tuning = daw.get("tuner", False)
        self.t3k_known = False
        self.synced = False
        self.last = "Joined a running rig: press a scene switch to sync"

    # ---------------------------------------------------------------- the signal path
    # TONE3000 blocks (left chain index) each toggle switches; LEAD's own pedal is slot 1 (CC 22 with it).
    BLOCK_TOGGLES = {0: ("boost",), 1: ("drive",)}
    ROLE_NAMES = {"boost": "Boost", "drive": "Drive", "amp": "Amp", "cab": "Cab", "echo": "Delay", "echo2": "Delay",
                  "ambience": "Room"}

    def chain(self):
        """What the guitar goes through right now, in order: the guitar match, the DAW stages
        this bank switches, the playing preset's blocks (both sides of a dual rig), each lit or
        not (None = unknown), with how it looks on the pedalboard (gear.describe)."""
        b = self.board
        sw_of = {s.key: sw for sw, s in self.row().items() if s.kind == "toggle"}  # toggle id -> its footswitch
        toggles = set(sw_of)
        clean = self.select > 63
        pc = self.clean_pc if clean else self.heavy_pc
        rig = b.rigs.get(pc) or {}
        g = self.guitar
        out = []

        stem = rig.get("_file") and t3k.rig_stem(rig)

        def add(entry, raw=None, daw=None, sw=None):
            # sw: the footswitch that toggles this piece of gear in this bank (the pedal is the switch)
            entry["gear"] = gear.describe(dict(entry, _block=raw or {}), rig, daw)
            if stem:  # a live knob's default: the preset as shipped (its marker and reset, D92)
                turns.mark_defaults(entry["gear"], stem)
            entry["sw"] = sw or 0
            out.append(entry)

        add({"role": "guitar", "name": "Guitar", "label": g.get("name", "").replace("Strandberg ", "").replace("Sterling ", ""),
             "detail": "reference" if g["id"] == qr.guitars.REFERENCE else qr.guitars.summary(g), "on": True, "daw": True})
        out[-1]["gear"]["look"] = g.get("look") or {}
        img = qr.guitars.image_for(g)
        out[-1]["gear"]["image"] = img.as_uri() if img else ""
        if "tuner" in toggles:  # first on the board, like a real one: SW10 mutes the rig and tunes
            add({"role": "tuner", "name": "Tuner", "label": "mutes the rig", "detail": "", "on": self.tuning, "daw": True},
                sw=sw_of["tuner"])
        thr = qr.guitars.gate_threshold(g)  # the Guitar Gate: before every amp, always on (D45)
        add({"role": "gate", "name": "Gate", "label": "measured" if g.get("gate") else "default",
             "detail": f"{thr:g} dB", "on": True, "daw": True}, daw={"threshold_db": thr, "measured": bool(g.get("gate"))})
        if "wah" in toggles and self.whammy_mode:  # SW6 + EXP A are the whammy with this guitar (D39)
            add({"role": "whammy", "name": "Whammy", "label": "EXP A", "detail": "",  # its live pitch: pedals()
                 "on": self.whammy["armed"], "daw": True}, sw=sw_of["wah"])
        elif "wah" in toggles:
            add({"role": "wah", "name": "Wah", "label": "EXP A", "detail": "", "on": self.daw["wah"], "daw": True}, sw=sw_of["wah"])
        if "vibe" in toggles:
            add({"role": "vibe", "name": "Vibe", "label": "Uni-Vibe-style", "detail": "", "on": self.daw["vibe"], "daw": True},
                daw=b.vibe.get(self.heavy_pc), sw=sw_of["vibe"])
        sides = [("", rig.get("left", []))] + ([("R", rig["right"])] if rig.get("right") else [])
        for side, blocks in sides:
            for i, blk in enumerate(blocks):
                if blk.get("type") == "insert":
                    continue
                default = bool(blk.get("enabled", True))
                on = default
                hits = []
                if not clean and not side:
                    lead_pedal = i == 0 and "lead" in toggles and b.fx.get(pc, {}).get("boost")
                    hits = [t for t in self.BLOCK_TOGGLES.get(i, ()) if t in toggles or lead_pedal]
                    if hits and not self.t3k_known:
                        on = None
                    elif hits:
                        on = default ^ (sum(self.flips.get(t, 0) for t in hits) % 2 == 1)
                role = blk.get("role", blk.get("type", ""))
                if side and role not in ("amp", "cab"):
                    continue  # the right side's echo / room mirror the left's
                detail = f"{blk['delay_ms']} ms" if blk.get("type") == "echo" and blk.get("delay_ms") else ""
                add({"role": role, "name": ("R " if side else "") + self.ROLE_NAMES.get(role, role.title()),
                     "label": short_label(blk.get("label", "")), "detail": detail, "on": on, "daw": False, "side": side}, blk,
                    sw=sw_of.get(hits[0], sw_of.get("lead")) if hits else None)
        for tid, name in (("octaver", "Octaver"), ("harmony", "Harmony")):
            if tid in toggles:
                add({"role": tid, "name": name, "label": "", "detail": "", "on": self.daw[tid], "daw": True},
                    sw=sw_of[tid])
        if "fx" in rig:  # rigd's effects section, in its order (D121), as the scene playing now has it
            scene = fx.scenes(rig["fx"])[int(self.fx.on["lead"])]
            known = self.toggle_on("lead") is not None
            for role in ("lead", "double", "mod", "delay", "reverb"):
                if role != "lead" and role not in rig["fx"]:
                    continue
                on = self.fx.on[role] if role in self.fx.on else bool(scene[f"{role}.on"])
                add({"role": f"fx-{role}", "name": gear.FX_NAMES[role], "label": "", "on": on if known else None, "daw": True,
                     "detail": f"{fx.times_ms(scene)[0]:g} ms" if role == "delay" else ""},
                    {"scene": scene, "lead": self.fx.on["lead"]}, sw=sw_of.get(role))
        if clean and "chorus" in rig:
            add({"role": "chorus", "name": "Chorus", "label": "clean", "detail": "", "on": True, "daw": True},
                daw=qr.CHORUS_DEFAULT | rig["chorus"])
        if rig:  # last on every board: the High Cut, a 24 dB/oct low-pass after everything (D91)
            hz = turns.kb.value(rig, "hicut.freq")
            add({"role": "hicut", "name": "High Cut", "label": "", "detail": f"{hz / 1000:g} kHz", "on": True, "daw": True},
                daw={"hz": hz})
        return out

    def record(self):
        """The record's own rig for the playing preset (its `record` field), or None."""
        if not self.synced:
            return None
        pc = self.clean_pc if self.select > 63 else self.heavy_pc
        return (self.board.rigs.get(pc) or {}).get("record")

    # ---------------------------------------------------------------- output
    def pedals(self):
        """The expression pedals alone: they stream (EXP at ~100 Hz, the whammy's glide at 250 Hz), so
        GuitarMood sends them on their own small channel instead of rebuilding the whole board."""
        return {
            "expA": ({"cc": qr.CC_WAH_SWEEP, "label": "Whammy", "live": self.whammy["armed"],
                      "value": None if self.whammy["raw"] is None else self.whammy["raw"] / 127,
                      "readout": self.whammy_readout(), "whammy": True}
                     if self.whammy_mode else
                     {"cc": qr.CC_WAH_SWEEP, "label": "Wah sweep", "value": self.exp[qr.CC_WAH_SWEEP],
                      "live": self.daw["wah"]}),
            "expB": {"cc": fcb.VOLUME_CC, "label": "Volume", "value": self.exp[fcb.VOLUME_CC], "live": True,
                     "readout": volume_readout(self.volume_db)},
        }

    def foot(self, switches):
        """The foot strip (D99): the FCB's ten switches as they are under the owner's feet right now, each
        with its job and its light. A preset bank plays its own switches; the practice (or film) bank's
        SW1-5 do that bank's jobs (the router's table), and its SW6-10 the preset's bank's top row."""
        mode = self.mode
        jobs = pedal_jobs(self.pedal_bank) if mode != PLAY else None
        if jobs is not None and self.games_jobs and self.pedal_bank == qr.fcb_router.practice_mod.SHORTS_BANK:
            jobs = dict(self.games_jobs)  # the mini-games' page is up: LEARN's bottom row is theirs (D111)
        cells = []
        gig_ctx = self.practice_ctx.get("gig") if mode == GIG else None
        for s in switches:
            if gig_ctx and s["sw"] <= 5:  # GIG's jobs on LEARN's bank (D110): the router's hook answers these
                from . import gig as gig_mod
                job = gig_mod.SWITCHES.get(gig_ctx.get("phase"), {}).get(s["sw"], "")
                label, detail = gig_mod.job_words(job, gig_ctx) if job else ("—", "")
                cells.append({"sw": s["sw"], "kind": "job" if job else "empty", "key": f"gig:{job}" if job else "",
                              "label": label, "detail": detail, "on": job == "pause", "known": True, "last": s["sw"] == self.job_sw})
            elif jobs is not None and s["sw"] <= 5:
                job = jobs.get(s["sw"], "")
                label, detail = (self.games_words.get(job) or job_words(job, self.practice_ctx)) if job else ("—", "")
                on = (job in ("practice", "play") and bool(self.practice_ctx.get("playing"))) or \
                     (job == "record" and bool(self.practice_ctx.get("recording"))) or \
                     (job == "film-go" and (self.practice_ctx.get("film") in FILMING or bool(self.practice_ctx.get("recording")))) or \
                     (job == "drill-cycle" and self.practice_ctx.get("drill") in ("drill", "chain"))
                cells.append({"sw": s["sw"], "kind": "job" if job else "empty", "key": job, "label": label, "detail": detail,
                              "on": on, "known": True, "last": s["sw"] == self.job_sw})
            else:
                cells.append({k: s.get(k) for k in ("sw", "kind", "key", "label", "detail", "on", "known", "last")})
        bank = self.pedal_bank if mode != PLAY else self.bank
        return {"mode": mode, "bank": bank, "presetBank": self.bank, "cells": cells}

    def snapshot(self):
        b = self.board
        bank = b.banks[self.bank]
        switches, row = [], self.row()
        for sw in range(1, 11):
            s = row.get(sw)
            if s is None:
                switches.append({"sw": sw, "kind": "empty", "key": "", "label": "—", "detail": "", "on": False,
                                 "known": True, "last": False})
                continue
            detail = s.detail
            if s.kind == "scene":  # never light a guess: an adopted rig shows "?" until a press
                on, known = self.synced and s.key == self.scene, self.synced
            elif s.kind == "song":
                on, known = self.synced and self.song_sw == sw, self.synced
            elif s.kind == "toggle":
                state = self.toggle_on(s.key)
                on, known = bool(state), state is not None
                if s.key in ("boost", "drive") and not detail:
                    detail = b.block_label(self.heavy_pc, s.key)
                    if b.block_default(self.heavy_pc, s.key) is None and self.t3k_known:
                        known = True  # an empty slot: the switch does nothing in this preset
                        detail = "empty slot in this preset"
            else:
                on, known = False, True
            key, label = s.key, s.label
            if s.key == "wah" and self.whammy_mode:  # this guitar has no tremolo: SW6 arms the whammy (D39)
                key, label, on, known = "whammy", "Whammy", self.whammy["armed"], True
                detail = f"EXP A dives {self.whammy_dive():+g} st"
            switches.append({"sw": sw, "kind": s.kind, "key": key, "label": label, "detail": detail,
                             "on": on, "known": known, "last": sw == self.last_sw, "cover": self._cover_of(bank, s)})
        song = bank.song
        ms = b.settings.get(bank.presets.get("heavy"), (None,))[0] if bank.kind == "scenes" else None
        facts = []
        if bank.kind == "scenes":
            facts = [f for f in (key_name(song) and f"Key {key_name(song)}",
                                 song.get("tempo_bpm") and f"{song['tempo_bpm']} BPM") if f]
        playing = ""
        if bank.kind == "scenes" and self.scene and self.synced:
            playing = bank.switches[next(sw for sw, s in bank.switches.items() if s.key == self.scene)].label
        elif self.song_sw:
            playing = bank.switches[self.song_sw].label
        numbers = sorted(b.banks)
        i = numbers.index(self.bank)
        nb = lambda n: {"number": n, "title": b.banks[n].title, "subtitle": b.banks[n].subtitle,
                        "name": b.banks[n].name, "tagline": b.banks[n].tagline} if n is not None else None
        return {
            "mode": self.mode, "foot": self.foot(switches),
            # the LEARN and FILM banks, from the router's tables: the mode bar's captions (D105)
            "modeBanks": {LEARN: qr.fcb_router.practice_mod.SHORTS_BANK, FILM: film_bank(), GIG: qr.fcb_router.practice_mod.SHORTS_BANK},
            "bank": self.bank, "bankKind": bank.kind, "title": bank.title, "subtitle": bank.subtitle,
            "name": bank.name, "tagline": bank.tagline,
            "facts": facts, "playing": playing, "synced": self.synced,
            "switches": switches,
            **self.pedals(),
            "tuning": self.tuning,
            "chain": self.chain(),
            "record": self.record(),
            "cover": self._playing_cover(),
            "reference": self._reference(),
            "presses": self.presses,
            "lastSw": self.last_sw or 0,
            "last": self.last + (" · on screen" if self.via == "screen" else ""),
            "via": self.via,
            "up": nb(numbers[i + 1] if i + 1 < len(numbers) else None),
            "down": nb(numbers[i - 1] if i > 0 else None),
            "banks": [dict(nb(n), current=n == self.bank, kind=b.banks[n].kind, cover=self._bank_cover(b.banks[n])) for n in numbers],
        }

