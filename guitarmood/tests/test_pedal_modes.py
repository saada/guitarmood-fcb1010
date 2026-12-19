"""Pedal modes and songs (experiments D100): the practice bank split into LEARN (bank 9) and FILM
(bank 8), the CHAIN drill on LEARN's SW4, a Section's own sound, song-first Find, looking at a bank
without playing it, and the headphone cues. Fake players and stubs: nothing plays aloud and no MIDI
leaves the process."""

import json

import pytest
from test_coaching import GRID, ClickPlayer
from test_practice import FakePlayer, drain, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import Board, fcb, peek, qr
from guitarmood.state import RigState

import cues as cues_mod  # noqa: E402
import practice  # noqa: E402
import practice_coach as pc  # noqa: E402

router = qr.fcb_router
LAYOUT = {(b, s): [tuple(e) for e in m] for b, s, m in fcb.layout()}


@pytest.fixture
def heard():
    return []


def with_grid(p, s=None):
    """The Section's bars, cached as if fetched (test_coaching's GRID: a bar every 2 s from 321)."""
    s = s or practice.load_section(p.section_path)
    f = pc._grid_file(s, p.grids_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(GRID))
    return len(pc.bars(GRID, s))


def state(section):
    return json.loads(section.with_name("practice-state.json").read_text())


def lib(section, **extra):
    """One Section in the library, current, with `extra` (its sound) saved in it."""
    d = section.with_name("sections")
    d.mkdir(exist_ok=True)
    s = {**json.loads(section.read_text()), "order": 1, **extra}
    (d / "solo.json").write_text(json.dumps(s))
    practice.select("solo", section)


# ---------------------------------------------------------------- LEARN (bank 9)
def test_learn_sw1_starts_todays_plan_first_then_plays_and_stops_the_loop(section, monkeypatch):
    calls = []
    monkeypatch.setattr(practice.Practice, "_plan_press", lambda self, arg: calls.append(arg) or f"plan {arg}")
    p = make(section)
    assert p.plan_run is None
    assert p.press("play") == "Practice 50 % · As I Am solo"  # the plan had no steps: the loop plays
    assert calls == ["start"] and p.on
    assert p.press("play") == "Practice off" and not p.on
    p.plan_run = {"state": "done"}  # a plan already ran today: SW1 is the loop alone
    assert p.press("play").startswith("Practice 50 %") and calls == ["start"]
    p.close()


def test_learn_sw4_goes_round_weak_spots_chain_whole(section, heard):
    p = make(section, player=ClickPlayer, cues=heard.append)
    s = practice.load_section(section)
    key = practice.section_key(s)
    n = with_grid(p, s)
    assert practice.pedal_status(section)["learn"][3]["label"] == "DRILL"
    text = p.press("drill-cycle")  # no weak spots yet (no passes): straight to the chain
    assert text.startswith("Chain: bar 24 of 24 first") and n == 24
    assert state(section)["loops"][key] == [23, 23] and state(section)["chain"][key] == {"from": 23, "bars": 24}
    assert practice.drill_mode(state(section), key) == "chain" and p.on and heard == ["chain"]
    assert practice.pedal_status(section)["learn"][3]["label"] == "WHOLE"
    assert p.press("drill-cycle") == "Whole Section: As I Am solo"
    assert key not in state(section).get("loops", {}) and key not in state(section).get("chain", {})
    assert heard == ["chain", "whole"]
    # with weak spots ranked, SW4 drills them first, then the chain
    p._write(lambda st: st.setdefault("drills", {}).__setitem__(key, [4, 5]) or st.setdefault("loops", {}).__setitem__(key, [4, 5]), "t")
    assert practice.drill_mode(state(section), key) == "drill"
    assert p.press("drill-cycle").startswith("Chain:")
    assert key not in state(section).get("drills", {})
    p.press("loop", "2-3")  # a loop set by hand ends the chain
    assert practice.drill_mode(state(section), key) == "whole"
    p.close()


class RunInPlayer(ClickPlayer):
    """ClickPlayer parked in the run-in: its wall-clock position otherwise lands mid-pass at random,
    and a between-pass cue is then (rightly) held for the next wrap, which this test doesn't drive."""

    def position(self):
        return float("-inf")


def test_the_chain_adds_a_bar_per_clean_pass_and_ends_on_the_whole_section(section, heard):
    p = make(section, player=RunInPlayer, cues=heard.append)
    s = practice.load_section(section)
    key = practice.section_key(s)
    with_grid(p, s)
    p.press("drill-cycle")
    drain(p)
    heard.clear()
    now = lambda: {"section": s, "key": key, "loop": state(section)["loops"][key], "first": 0}
    p._passed(now(), 0.5, {"score": 70, "clean": False})
    assert state(section)["chain"][key]["from"] == 23  # not clean: it waits
    p._passed(now(), 0.5, {"score": 96, "clean": True})
    assert state(section)["loops"][key] == [22, 23] and heard == ["step-up"]
    for _ in range(22):
        p._passed(now(), 0.5, {"score": 96, "clean": True})
    assert state(section)["loops"][key] == [0, 23]
    p._passed(now(), 0.5, {"score": 96, "clean": True})  # the first bar came out clean: done
    assert key not in state(section).get("chain", {}) and key not in state(section).get("loops", {})
    assert heard[-1] == "chain-done" and p.speed == 0.5  # the chain never moved the speed
    p.close()


# ---------------------------------------------------------------- the headphone cues
def test_speed_is_spoken_and_cues_turn_off(section, heard):
    p = make(section, cues=heard.append)
    p.press("practice")
    p.press("faster")
    p.press("slower")
    assert heard == ["speed-55", "speed-50"]
    assert p.press("cues", "off") == "Headphone cues off" and not practice.pedal_status(section)["cues"]
    p.press("faster")
    assert heard == ["speed-55", "speed-50"]
    p.press("cues", "on")
    p.close()


def test_a_clean_chime_waits_for_the_run_in(section, heard):
    p = make(section, player=ClickPlayer, cues=heard.append)
    p.press("practice")
    drain(p)

    class At:  # the loop's playhead, wherever the test puts it
        pos = 330.0

        def position(self):
            return self.pos
    p.player, p.now = At(), {**p.now, "first": 321.0}
    s = practice.load_section(section)
    p._passed({"section": s, "key": practice.section_key(s), "loop": None, "first": 321.0}, 0.5, {"score": 97, "clean": True})
    assert heard == [] and p._cue_wait == ["clean"]  # mid-pass: held
    p._flush_cues()  # the loop wrapped: its run-in
    assert heard == ["clean"]
    p.player.pos = 320.0  # in the run-in already: at once
    p._passed({"section": s, "key": practice.section_key(s), "loop": None, "first": 321.0}, 0.5, {"score": 97, "clean": True})
    assert heard == ["clean", "clean"]
    p.player = None
    p.close()


def test_every_cue_is_a_short_quiet_file():
    import subprocess
    for n in cues_mod.names():
        f = cues_mod.path(n)
        assert f.is_file(), n
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                             capture_output=True, text=True).stdout
        assert 0.2 < float(out) < 2.0, (n, out)
        assert cues_mod.peak_db(f) <= cues_mod.LEVEL_DBFS + 0.5, n
    assert cues_mod.speed_cue(0.85) == practice.cue_name_speed(0.85) == "speed-85"
    assert {practice.cue_name_speed(x / 100) for x in range(50, 101, 5)} <= set(cues_mod.names())


def test_the_cue_player_plays_one_after_another(tmp_path):
    for n in ("a", "b"):
        (tmp_path / f"{n}.flac").write_bytes(b"x")
    ran = []
    player = cues_mod.Player(run=lambda cmd, **kw: ran.append(cmd[-1]), cues_dir=tmp_path)
    player._target = "agentd-null"  # never looked up in a test
    player.idle_s = 0.05
    player("a", "missing", "b")
    player.wait(2)
    assert [r.rsplit("/", 1)[-1] for r in ran] == ["a.flac", "b.flac"] and player.played == ["a", "b"]


# ---------------------------------------------------------------- FILM (bank 8)
def test_film_sw1_arms_then_rolls_and_stops(section, heard, monkeypatch):
    lib(section)
    import filming
    started = []
    monkeypatch.setattr(filming.Session, "start", lambda self: started.append(self.section_id) or "rolling")
    p = make(section, cues=heard.append)
    assert p.press("film-go") == "FILM IT armed · As I Am solo · SW1 again starts 3 Takes (or START)"
    assert heard == ["film"] and p.film.state == "armed"
    assert p.press("film-go") == "rolling" and started == ["solo"]
    p.film.state = "between"  # filming: SW1 stops it, SW5 waits
    monkeypatch.setattr(filming.Session, "stop", lambda self: "stopping")
    assert p.press("film-next").startswith("FILM IT is filming")
    assert p.press("film-go") == "stopping" and heard[-1] == "stopped"
    p.film = None
    p.close()


def test_film_retake_keep_and_hear_last_on_a_take(section, heard):
    lib(section)
    played = []

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            played.append("stop")

        def wait(self, t=None):
            return 0
    p = make(section, cues=heard.append, hear=lambda d: played.append(d.name) or Proc())
    assert p.press("keep") == "No Take to keep"
    assert p.press("hear-last") == "No Take yet"
    p.press("record")  # a Take, from the phone (the old SW4)
    drain(p)
    assert p.press("film-go") == "Take 1 stopped · kept"  # SW1 on a Take started elsewhere: stop and keep
    drain(p)
    p.press("record")
    drain(p)
    first = p.take  # the Take itself: a retake in the same second reuses its folder name
    assert p.press("retake") == "Take 2 stopped · discarded · again" and heard[-1] == "again"
    drain(p)
    wait_for(lambda: p.take is not None and p.take is not first)
    assert p.take["state"] == "recording"
    assert p.press("keep") == "Take 2 stopped · kept" and heard[-1] == "kept"  # the discarded 2 went: this is 2
    drain(p)
    assert p.press("hear-last").startswith("Hearing the last Take · as-i-am-solo")
    drain(p)
    assert played and played[0] != "stop"
    assert p.press("hear-last") == "Stopped hearing the Take"
    drain(p)
    assert played[-1] == "stop"
    p.close()


def test_film_next_moves_to_the_next_section(section):
    d = section.with_name("sections")
    d.mkdir()
    song = json.loads(section.read_text())["record"]
    for k, sid in enumerate(("solo", "riff")):
        (d / f"{sid}.json").write_text(json.dumps({"name": sid.title(), "record": song, "cue": 10 * k, "end": 10 * k + 9,
                                                   "order": k}))
    practice.select("solo", section)
    p = make(section)
    assert p.press("film-next") == "Section 2/2 Riff · SW1 practices it"
    p.close()


# ---------------------------------------------------------------- a Section's sound
def test_a_sections_sound_is_asked_for_once_at_the_start(section):
    lib(section, sound={"bank": 0, "switch": 3, "pc": 36, "name": "Train of Thought"}, pitch_st=-1)
    asked = []
    p = make(section, on_sound=lambda snd, pitch, name: asked.append((snd["name"], pitch, name)))
    p.press("practice")
    assert asked == [("Train of Thought", -1, "As I Am solo")]
    p.press("faster")
    p.press("loop", "2-3")
    p.press("hear", "song")
    assert len(asked) == 1  # never mid-pass: only a start (or a new Section) asks
    p.close()


def test_the_router_sends_the_sounds_switch_unless_it_plays_already():
    seen = []

    class Client:
        def event_output(self, ev, port=None):
            pass

        def drain_output(self):
            pass

    r = router.Router(on_events=lambda addr, ev: seen.append((addr, ev)), watch=False, table=LAYOUT)
    r.client, r._alsa_event = Client(), lambda e: e
    tot = {"bank": 0, "switch": 3, "pc": 36, "name": "Train of Thought"}
    r._sound(tot, -1, "In the Name of God")
    assert seen[0][0] == (0, 3) and seen[0][1][:len(LAYOUT[(0, 3)])] == LAYOUT[(0, 3)]
    assert seen[-1] == (None, [("sound", -1, "In the Name of God")])
    assert r.translator.preset_bank == 0  # LEARN's top row is Train of Thought's bank now
    seen.clear()
    r._sound(tot, None, "again")
    assert seen == []  # it plays already: no reload (that would reset LEAD and DELAY)
    moved = {"bank": 4, "switch": 5, "pc": 36, "name": "Train of Thought"}  # the preset moved: found by its PC
    assert r.translator.sound_address(moved) == (0, 3)
    assert r.translator.sound_address({"bank": 9, "switch": 1, "pc": 999}) is None


def test_studio_saves_the_songs_suggested_sound_and_pitch(tmp_path, monkeypatch):
    import studio
    import subprocess
    records = tmp_path / "records"
    records.mkdir()
    sec = tmp_path / "shorts" / "section.json"
    sec.parent.mkdir()
    monkeypatch.setattr(studio, "RECORDS", records)
    monkeypatch.setattr(practice, "SECTION", sec)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
                    "-metadata", "title=The Trooper (2015 Remaster)", "-metadata", "artist=Iron Maiden",
                    str(records / "trooper.flac")], check=True)
    s = studio.save_section("trooper", "the twin lines", 6.0, 12.0)
    assert s["sound"] == {"bank": 1, "switch": 1, "pc": 0, "name": "Maiden Heavy"} and "pitch_st" not in s
    s = studio.set_section_sound(s["id"], pitch_st=-1)
    assert s["pitch_st"] == -1 and s["sound"]["name"] == "Maiden Heavy"
    s = studio.save_section("trooper", "the twin lines", 6.0, 12.5, section_id=s["id"])  # an edit keeps both
    assert s["sound"]["name"] == "Maiden Heavy" and s["pitch_st"] == -1
    s = studio.set_section_sound(s["id"], sound=None)
    assert "sound" not in s
    assert practice.load_section(practice.library_dir() / f"{s['id']}.json")["pitch_st"] == -1


# ---------------------------------------------------------------- song-first Find, and looking without playing
def test_every_song_in_songs_csv_is_on_the_board():
    import csv
    rows = list(csv.DictReader(open(fcb.SONGS_CSV)))
    assert len(fcb.recipes()) == len(rows) >= 40  # no row names a preset the board lost
    assert fcb.recipe_for("Hallowed Be Thy Name")["preset"] == "Maiden Clean"
    assert fcb.suggest_sound("Stream of Consciousness", "Dream Theater - Topic", "Train of Thought")["name"] == "Train of Thought"


def test_looking_at_a_bank_shows_it_and_plays_nothing():
    board = Board()
    st = RigState(board)
    pc = next(e[2] for e in LAYOUT[(1, 1)] if e[0] == "pc" and e[1] == 0)
    st.feed(("addr", 1, 1))
    st.feed(("pc", 0, pc))  # Maiden Heavy plays
    live = st.snapshot()
    look = peek(st, 6, live)
    assert look["bank"] == 6 and look["peek"] == 6 and look["playingBank"] == 1
    assert [s["label"] for s in look["switches"][:5]] == [s.label for s in board_bank(board, 6)]
    assert not any(s["on"] for s in look["switches"][:5])  # nothing in bank 6 plays
    assert look["playing"] == live["playing"] and look["chain"] == live["chain"]
    assert "press a switch to play" in look["last"]
    assert st.bank == 1 and st.song_sw == 1  # the rig's state is untouched
    assert peek(st, 1, live) is live and peek(st, None, live) is live


def board_bank(board, n):
    bank = board.banks[n]
    return [bank.switches[sw] for sw in range(1, 6)]
