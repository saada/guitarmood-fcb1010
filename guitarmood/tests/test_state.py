from pathlib import Path

import pytest

from guitarmood.board import Board, fcb, qr, t3k
from guitarmood.state import RigState, parse

LOG = Path(__file__).parent / "fixtures/fcb-live.log"  # the first live session on the old era-bank layout


@pytest.fixture(scope="module")
def board():
    return Board()


def replay(board, lines):
    st, actions = RigState(board), []
    for line in lines:
        if (ev := parse(line)) and (act := st.feed(ev)):
            actions.append(act)
    return st, actions


def burst(*events):
    out = []
    for e in events:
        if e[0] == "pc":
            out.append(f" 24:0   Program change          {e[1]}, program {e[2]}")
        else:
            out.append(f" 24:0   Control change          {e[1]}, controller {e[2]}, value {e[3]}")
    return out


def by_sw(snap):
    return {s["sw"]: s for s in snap["switches"]}


def test_parse():
    assert parse(" 24:0   Program change          1, program 16") == ("pc", 1, 16)
    assert parse(" 24:0   Control change          0, controller 81, value 127") == ("cc", 0, 81, 127)
    assert parse(" 24:0   Note on                 0, note 112, velocity 100") is None


def test_board_matches_rig(board):
    assert board.start_bank == 1  # Maiden: the session starts on Maiden Heavy
    assert sorted(board.banks) == [0, 1, 2, 3, 4, 5, 6, 7]
    # Dream Theater, bank 0 (D41, D42): one distorted preset per album and its clean; LEAD and DELAY are pedals.
    assert board.banks[0].title == "Dream Theater" and board.banks[0].kind == "songs"
    assert [board.banks[0].switches[sw].label for sw in range(1, 11)] == \
        ["Images and Words", "I&W Clean", "Train of Thought", "ToT Clean", "Octavarium", "Wah", "Chorus", "Lead", "Delay", "Tuner"]
    assert [board.messages(0, sw)[0] for sw in range(1, 6)] == [("pc", 0, pc) for pc in (34, 33, 36, 35, 37)]
    assert board.banks[0].switches[8].detail == "the solo: louder, mids"
    assert board.switches(0, 34)[8].detail.endswith("its pedal · delay")  # Images and Words: its TS9 and its delay
    # Maiden, bank 1 (D41): a song bank with LEAD and DELAY pedals and the twin-guitar harmony.
    assert board.banks[1].kind == "songs" and board.banks[1].title == "Maiden"
    assert [board.banks[1].switches[sw].label for sw in range(1, 11)] == \
        ["Maiden Heavy", "Maiden Clean", "Maiden Acoustic", "—", "—", "Wah", "Harmony", "Lead", "Delay", "Tuner"]
    assert board.banks[1].switches[7].detail.startswith("a 3rd above ·")
    # SW7 names the key on every Maiden song, not only the one whose file has the song block: the harmony plays the same.
    assert [board.switches(1, pc)[7].detail for pc in (0, 1, 2)] == ["a 3rd above · E minor"] * 3
    assert [board.banks[n].title for n in (2, 3, 4)] == ["80s", "80s Clean", "Variety"]
    assert board.banks[2].switches[1].label == "Van Halen I"
    # The three 80s banks: SW7 is the song's chorus (not the octaver), SW8 LEAD, SW9 its delay (rigd, D121).
    for bank in (2, 3, 6):
        assert [board.banks[bank].switches[sw].label for sw in (6, 7, 8, 9, 10)] == \
            ["Wah", "Chorus", "Lead", "Delay", "Tuner"], bank
    assert board.switches(6, 27)[7].label == "Phase 90" and board.switches(6, 23)[7].label == "Chorus"  # Eruption's own
    assert [board.banks[3].switches[sw].label for sw in range(1, 6)] == \
        ["Is This Love", "Rule the World", "Every Breath You Take", "Hysteria Clean", "This Charming Man"]
    assert board.banks[4].switches[1].label == "Comfortably Numb"
    assert [board.banks[4].switches[sw].label for sw in (7, 8)] == ["Octaver", "Lead"]
    assert board.banks[5].title == "Modern" and board.banks[5].kind == "songs"
    assert [board.banks[5].switches[sw].label for sw in (1, 5, 7, 8, 9)] == \
        ["Satan Full Rig", "Stormblade", "Octaver", "Lead", "Drive"]
    # 80s Leads: one UP from Modern, PCs 23-27.
    assert board.banks[6].title == "80s Leads" and board.banks[6].kind == "songs"
    assert [board.banks[6].switches[sw].label for sw in range(1, 6)] ==         ["Who's Crying Now", "Sweet Child O' Mine", "Crazy Train", "Master of Puppets", "Eruption"]
    assert [board.messages(6, sw)[0] for sw in range(1, 6)] == [("pc", 0, pc) for pc in range(23, 28)]
    # Legends: the last bank (one UP from 80s Leads), PCs 28-32; SW7 is the vibe, the rest the 80s row.
    assert board.banks[7].title == "Legends" and board.banks[7].kind == "songs"
    assert [board.banks[7].switches[sw].label for sw in range(1, 11)] == \
        ["Pride and Joy", "Voodoo Child", "Bohemian Rhapsody", "Whole Lotta Love", "Back in Black",
         "Wah", "Vibe", "Lead", "Delay", "Tuner"]
    assert [board.messages(7, sw)[0] for sw in range(1, 6)] == [("pc", 0, pc) for pc in range(28, 33)]


def test_a_song_change_turns_the_last_songs_effects_off(board):
    """D121: a song loads with exactly its own effects. The wah, octaver, vibe and harmony are DAW
    toggles that used to survive a song change; the burst now sends each one's absolute off."""
    for bank, sw, tid in ((7, 7, "vibe"), (4, 7, "octaver"), (1, 7, "harmony"), (2, 6, "wah")):
        st = RigState(board)
        for ev in board.messages(bank, 1) + board.messages(bank, sw):
            st.feed(ev)
        assert st.daw[tid], tid
        for ev in board.messages(bank, 2):
            st.feed(ev)
        assert not any(st.daw.values()), tid


def test_the_chorus_follows_the_song(board):
    """D121: the chorus is rigd's, on or off as each song loads, and SW7 flips it from there."""
    st = RigState(board)
    lit = lambda: by_sw(st.snapshot())[7]["on"]  # noqa: E731
    for ev in board.messages(3, 1):  # Is This Love: on at load
        st.feed(ev)
    assert lit()
    for ev in st.resolve(board.messages(3, 7, st.heavy_pc)):
        assert ev == ("cc", 11, 20, 0)  # the first stomp turns it off, as an absolute value
        st.feed(ev)
    assert not lit()
    for ev in board.messages(3, 3):  # Every Breath You Take: its own chorus, on
        st.feed(ev)
    assert lit() and by_sw(st.snapshot())[7]["detail"] == "0.5 Hz"


def test_maiden_lead_and_delay_are_the_effects_sections(board):
    heavy = board.rigs[0]
    assert not {"echo", "echo2", "ambience"} & {b["role"] for s in ("left", "right") for b in heavy[s]}
    assert heavy["fx"]["delay"]["time"] == 375 and heavy["fx"]["delay"]["on"] is False
    assert board.messages(1, 8) == [("fx", "lead")] and board.messages(1, 9) == [("fx", "delay")]
    st = RigState(board)
    for ev in board.messages(1, 1):
        st.feed(ev)
    assert st.resolve([("fx", "lead")]) == [("cc", 0, 22, 127), ("cc", 11, 110, 127)]  # Gers' GE-7 with the lead scene
    assert st.resolve([("fx", "delay")]) == [("cc", 11, 40, 127)]


def test_maiden_song_sends_its_harmony_key(board):
    """D41: Maiden is a song bank. Its heavy song still loads the harmony partner on ch 3, and the
    helper side still sends the song's harmony key and solo echo time."""
    harmony = fcb.HARMONY_PARTNERS[0]
    st, actions = replay(board, burst(("pc", 0, 0), ("pc", 2, harmony), ("cc", 0, 80, 63), ("cc", 0, 81, 0)))
    snap = st.snapshot()
    assert (snap["bank"], snap["playing"]) == (1, "Maiden Heavy")
    assert actions == [("song", 0)]
    st2, actions2 = replay(board, burst(("pc", 0, 1), ("pc", 1, 1), ("cc", 0, 80, 63), ("cc", 0, 81, 127)))
    assert (st2.snapshot()["playing"], actions2) == ("Maiden Clean", [])


def test_toggles_reset_on_preset_load(board):
    load = burst(*[e for e in board.messages(1, 1)])
    st, _ = replay(board, load + burst(("cc", 0, 22, 127), ("cc", 11, 110, 127), ("cc", 11, 40, 127), ("cc", 0, 25, 127)))
    sw = by_sw(st.snapshot())
    assert sw[8]["on"] and sw[9]["on"] and sw[7]["on"]  # LEAD and DELAY (off in the preset) on; harmony on
    for line in load:
        st.feed(parse(line))
    sw = by_sw(st.snapshot())
    assert not sw[8]["on"] and not sw[9]["on"], "a preset load puts LEAD and DELAY back to the preset's state"
    assert not sw[7]["on"], "and the harmony off (D121)"


def test_tuner_action(board):
    st, actions = replay(board, burst(("cc", 0, 28, 127), ("cc", 0, 28, 127), ("cc", 0, 28, 127)))
    assert actions == [("tuner", True), ("tuner", False), ("tuner", True)]
    assert by_sw(st.snapshot())[10]["on"]


# The live log predates the bank redesign: re-address its Program Changes to the new layout
# (old Maiden era presets -> the Maiden bank, old song presets -> 80s / variety switches).
HARMONY_PC = fcb.HARMONY_PARTNERS[0]  # generated after the last rigs/ file
OLD_PC = {**{pc: 0 for pc in range(15, 36, 3)}, **{pc: 1 for pc in range(16, 36, 3)},
          **{pc: 2 for pc in range(17, 36, 3)}, **{pc: HARMONY_PC for pc in range(36, 43)},  # the generated Maiden Harmony
          0: 8, 6: 9, 8: 10, 5: 11, 14: 12, 1: 3, 2: 4, 3: 5, 4: 6, 7: 7, 9: 3, 10: 4, 11: 5, 12: 6, 13: 7}


def readdress(line):
    ev = parse(line)
    if ev and ev[0] == "pc":
        return burst(("pc", ev[1], OLD_PC[ev[2]]))[0]
    return line


def test_live_session_replay(board):
    st, actions = replay(board, [readdress(line) for line in LOG.read_text().splitlines()])
    snap = st.snapshot()
    # The session ended on the old Maiden RHYTHM burst: now the Maiden bank's heavy song, PC 0.
    assert (snap["bank"], snap["title"], snap["playing"]) == (1, board.banks[1].title, "Maiden Heavy")
    assert snap["synced"]
    assert {a[0] for a in actions} == {"song", "tuner"}
    assert snap["tuning"] == (sum(a[0] == "tuner" for a in actions) % 2 == 1)
    assert snap["expA"]["value"] is not None and snap["expB"]["value"] is not None
    assert snap["up"]["number"] == 2 and snap["down"]["number"] == 0


def test_screen_press_equals_pedal_burst(board):
    """A click sends what a stomp reaches the rig as: the router's layout, the pedal's own
    messages first, then each preset's DAW chorus and tail CCs (D31)."""
    layout = {(b, s): list(m) for b, s, m in fcb.layout()}
    for bank in range(10):
        for sw in range(1, 11):
            assert board.messages(bank, sw) == layout.get((bank, sw), [])
    def own(bank, sw, n):
        return board.messages(bank, sw)[:n]
    harmony = fcb.HARMONY_PARTNERS[0]  # generated, so it follows the last rigs/ file
    assert own(1, 1, 4) == [("pc", 0, 0), ("pc", 2, harmony), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]  # Maiden Heavy + partner
    assert own(1, 2, 4) == [("pc", 0, 1), ("pc", 1, 1), ("cc", 0, 80, 63), ("cc", 0, 81, 127)]  # Maiden Clean, clean rig
    assert own(2, 1, 3) == [("pc", 0, 3), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]
    assert own(3, 1, 3) == [("pc", 0, 18), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]  # 80s Clean: Is This Love
    assert own(5, 1, 3) == [("pc", 0, 13), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]
    assert own(6, 1, 3) == [("pc", 0, 23), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]  # 80s Leads: Who's Crying Now
    assert board.messages(6, 7) == [("fx", "mod")]
    assert board.messages(6, 7, 27) == [("cc", 0, qr.CC_VIBE, 127)]  # Eruption's SW7 is its Phase 90
    assert own(7, 1, 3) == [("pc", 0, 28), ("cc", 0, 80, 63), ("cc", 0, 81, 0)]  # Legends: Pride and Joy
    assert board.messages(7, 7) == [("cc", 0, qr.CC_VIBE, 127)]
    assert ("cc", 0, qr.CC_CLEAN_CHORUS, 0) in board.messages(1, 2)  # its chorus is rigd's now (D121)
    assert board.messages(0, 7) == [("fx", "mod")]  # Dream Theater: the 80s row


T3K = ("boost", "drive")


def test_every_switch_lights_itself(board):
    """For every bank and switch, the layout's own messages light that switch on screen."""
    for bank in board.banks:
        for sw in range(1, 11):
            events = board.messages(bank, sw)
            if not events:
                continue
            st = RigState(board)
            for ev in board.messages(bank, 1):  # land in the bank first, as the screen always is
                st.feed(ev)
            if sw == 1:
                st = RigState(board)
            events = board.messages(bank, sw, st.heavy_pc)  # the song's own effect on that switch (D121)
            for ev in events:
                st.feed(ev)
            snap = st.snapshot()
            assert snap["bank"] == bank, (bank, sw)
            s = by_sw(snap)[sw]
            if s["key"] in T3K and not s["known"]:
                continue
            if s["key"] in T3K and board.block_default(st.heavy_pc, s["key"]) is None:
                assert not s["on"] and s["detail"] == "empty slot in this preset", (bank, sw)  # e.g. a clean song's SW8
                continue
            if s["key"] in ("delay", "mod") and st.board.fx[st.heavy_pc]["scenes"][0][s["key"]]:
                assert not s["on"], (bank, sw)  # on at load: one press turns it off
                continue
            if s["key"] in T3K and board.block_default(st.heavy_pc, s["key"]):
                assert not s["on"], (bank, sw)  # on in the preset: one press turns it off
            else:
                assert s["on"], (bank, sw, s)


def test_midi_hex():
    from guitarmood.engine import midi_hex
    assert midi_hex(("pc", 1, 22)) == ["C1", "16"]
    assert midi_hex(("cc", 0, 81, 127)) == ["B0", "51", "7F"]


def test_adopted_rig_never_guesses(board):
    st = RigState(board)
    st.adopt({"wah": True, "harmony": False, "tuner": False})
    sw = by_sw(st.snapshot())
    assert not any(s["on"] for s in sw.values() if s["kind"] in ("scene", "song")), "nothing lit before a press"
    assert not sw[1]["known"] and not sw[8]["known"], "songs and TONE3000 blocks are unknown"
    assert sw[6]["on"] and sw[6]["known"], "wah comes from the saved Qtractor session"
    for line in burst(("pc", 0, 0), ("pc", 2, fcb.HARMONY_PARTNERS[0]), ("cc", 0, 80, 63), ("cc", 0, 81, 0)):
        st.feed(parse(line))
    snap = st.snapshot()
    assert snap["synced"] and snap["bank"] == 1 and snap["playing"] == "Maiden Heavy" and by_sw(snap)[8]["known"]


def test_pcs_run_without_gaps():
    """TONE3000 loads presets by position, so rigs/ files plus the generated harmony presets must
    run 0..N with no gap (tone3000.py build refuses one; D32 shipped 34-38 with 33 empty)."""
    assert [r["pc"] for r in t3k.load_rigs()] == list(range(len(t3k.load_rigs())))


def test_banks_have_display_names_and_search_finds_presets_across_banks():
    from guitarmood.board import Board
    board = Board()
    names = {b.title: b.name for b in board.banks.values()}
    assert names.get("80s Leads") == "Guitar Heroes" and names.get("Maiden") == "Iron Maiden"
    assert all(b.tagline for b in board.banks.values())
    idx = board.index()
    hit = [e for e in idx if all(w in e["text"] for w in ("ozzy", "1980"))]
    assert [e["label"] for e in hit] == ["Crazy Train"] and hit[0]["bankName"] == "Guitar Heroes"
    assert {e["kind"] for e in idx} <= {"song", "scene", "recipe"} and len(idx) >= 30  # Maiden plays songs since D41
    trooper = [e for e in idx if all(w in e["text"] for w in ("trooper",))]  # rigs/songs.csv (D100)
    assert [(e["label"], e["kind"], e["bank"], e["sw"]) for e in trooper] == [("The Trooper", "recipe", 1, 1)]
    assert "HARMONY" in trooper[0]["tip"] and trooper[0]["preset"] == "Maiden Heavy"
    assert all(1 <= e["sw"] <= 5 for e in idx)
