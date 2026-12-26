"""DOCTOR (doctor.py, doctor_bridge.py): every simulated fault named with the right cause and fix, the
readers on tool text, and the bridge with stub facts and stub fixes. Nothing here touches the owner's rig:
no pw-link, wpctl, pw-metadata or restart ever runs (the fixes are stubs)."""

import json
import time
from pathlib import Path

import pytest

from guitarmood import doctor, onboarding
from guitarmood.doctor_bridge import Doctor, default_fixes

SCENARIOS = json.loads((Path(__file__).parent / "fixtures/doctor_scenarios.json").read_text())


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_each_fault_is_named_with_its_fix(sc):
    v = doctor.diagnose(sc["facts"])
    assert v["cause"] == sc["cause"], v["headline"]
    assert v["action"] == sc["action"]
    if sc["cause"]:
        assert v["headline"] and v["fix"], "a cause always comes with words to fix it"
    else:
        assert v["level"] == "ok"
    assert len(v["headline"]) <= 60, "a headline fits a banner line at 2 m"


def test_only_what_stops_the_sound_is_a_stop():
    stops = {s["id"] for s in SCENARIOS if doctor.diagnose(s["facts"])["level"] == "stop"}
    assert stops == {"rig-error", "rig-down", "scarlett-unplugged", "no-interface", "guitar-unlinked", "out-unlinked",
                     "input-muted", "input-low", "exp-b-heel-playing", "silent-stuck", "silent-preset",
                     "combo-unplugged-crackles-heel", "combo-down-router"}


def test_the_owners_own_silences_never_read_as_a_stuck_rig():
    base = next(s["facts"] for s in SCENARIOS if s["id"] == "healthy")
    for change in ({"tuner": True}, {"volume_db": -60.0}, {"volume_db": None}):
        v = doctor.diagnose({**base, **change, "out_db": -120.0, "silences": 2})
        assert v["cause"] in ("tuner", "volume") and not any(x["cause"] == "silence" for x in v["findings"])


def test_a_guitar_that_just_stopped_is_not_a_stuck_rig():
    base = next(s["facts"] for s in SCENARIOS if s["id"] == "healthy")
    v = doctor.diagnose({**base, "in_peak": -18.0, "in_db": -80.0, "out_db": -120.0, "silent": False})  # D114
    assert v["level"] == "ok" and not v["findings"]


def test_nothing_known_is_not_all_good():
    assert doctor.diagnose({})["headline"] == "Checking…"
    assert doctor.diagnose({"engine": "demo"})["headline"].startswith("View only")


def test_checks_and_chain_say_what_was_looked_at():
    sc = next(s for s in SCENARIOS if s["id"] == "exp-b-heel-playing")
    v = doctor.diagnose(sc["facts"])
    names = [c["name"] for c in v["checks"]]
    for n in ("The rig", "Audio interface", "Guitar into the rig", "Volume pedal (EXP B)", "Dropouts", "CPU", "The rig's journal"):
        assert n in names
    stages = {c["stage"]: c for c in v["chain"]}
    assert [c["stage"] for c in v["chain"]] == ["GUITAR", "INPUT", "RIG", "TUNER", "VOLUME", "OUT"]
    assert stages["VOLUME"]["level"] == "bad" and stages["GUITAR"]["level"] == "ok", "where the sound stops"
    assert all(c["level"] in ("ok", "warn", "bad", "off") for c in v["checks"])


# ------------------------------------------------------------------ readers
def test_link_state_ignores_our_own_taps():
    pairs = [("guitarmood-silence-out:x", "rigd-front:in"), ("rigd-bus:out_l", "guitarmood-silence-out:input_FL")]
    assert doctor.link_state(pairs, "rigd-front:in", ("rigd-bus:out_l", "rigd-bus:out_r")) == {"guitar_in": False, "out": False}
    pairs += [("Scarlett:capture_FR", "rigd-front:in"), ("rigd-bus:out_l", "Scarlett:playback_FL")]
    assert doctor.link_state(pairs, "rigd-front:in", ("rigd-bus:out_l", "rigd-bus:out_r")) == {"guitar_in": True, "out": True}


def test_capture_state_reads_mute_and_volume():
    node = {"id": 57, "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.description": "Input 2", "media.class": "Audio/Source"},
                     "params": {"Props": [{"mute": True, "channelVolumes": [0.3]}]}}}
    assert doctor.capture_state([node], "Input 2") == {"found": True, "id": 57, "muted": True, "volume": 0.3}
    assert doctor.capture_state([node], "Input 1") == {"found": False}


def test_journal_clue_names_the_newest_telltale():
    lines = ["rigd: guitar port a didn't link, trying the next", "rigd: no guitar port linked (a, b)", "ok"]
    assert doctor.journal_clue(lines) == "rigd found no guitar port to link"
    assert doctor.journal_clue(["thread 'main' panicked at src/main.rs:12"]) == "rigd crashed"
    assert doctor.journal_clue(["all fine"]) == ""


# ------------------------------------------------------------------ the bridge, on stubs
class FakeHealth:
    def __init__(self):
        self.state = {"rig": {"level": "ok"}, "audio": {"level": "ok", "xruns": 0, "load": 40},
                      "preset": {"level": "ok"}, "disk": {"level": "ok", "free_gb": 40.0}, "usb": {"level": "ok"}}
        self.v = {"temp": 60.0, "top": [], "quantum": 512, "rig_quantum": 512, "in_peak": -18.0, "out_db": -20.0}

    def vitals(self):
        return dict(self.v)


class FakeRig:
    tuning = False
    volume_db = 0.0


class FakeBridge:
    def __init__(self):
        self.status = {"engine": "live", "detail": "", "fcb": True, "router": True}
        self.rig = FakeRig()


def make(qapp, slow=None, fixes=None, heard=None):
    calls = []
    healthy = {"interface": {"present": True, "name": "Scarlett 2i2 USB", "known": True},
               "links": {"guitar_in": True, "out": True}, "capture": {"found": True, "muted": False, "volume": 1.0}}
    state = {"slow": dict(healthy)}

    def slow_fn(running, engine, watched, full=True):
        calls.append((running, engine))
        return dict(state["slow"])
    d = Doctor(health=FakeHealth(), bridge=FakeBridge(), slow=slow or slow_fn, fixes=fixes or {}, overrides={},
               interval=0, heard=heard or (lambda db: None))
    return d, state, calls


def spin(qapp, until, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end and not until():
        qapp.processEvents()
        time.sleep(0.01)
    return until()


def test_the_bridge_names_a_fault_from_slow_facts_and_a_stub_fix_clears_it(qapp):
    ran = []

    def relink():
        ran.append("relink")
        state["slow"]["links"] = {"guitar_in": True, "out": True}
        return "Linked: guitar → rig"
    d, state, calls = make(qapp, fixes={"relink": {"run": relink, "thread": True}})
    assert spin(qapp, lambda: d.level == "ok")
    state["slow"]["links"] = {"guitar_in": False, "out": True}
    d.recheck()
    assert spin(qapp, lambda: d.cause == "guitar_link")
    assert d.banner and d.action == "relink" and d.actionLabel == "RE-LINK THE PORTS"
    d.runFix("relink")
    assert spin(qapp, lambda: d.said.startswith("Linked"))
    d.recheck()
    assert spin(qapp, lambda: d.cause == "")
    assert ran == ["relink"] and not d.banner


def test_a_fix_the_bridge_doesnt_have_shows_no_button(qapp):
    d, state, _ = make(qapp)
    state["slow"]["links"] = {"guitar_in": False, "out": True}
    d.recheck()
    assert spin(qapp, lambda: d.cause == "guitar_link")
    assert d.action == "" and d.actionLabel == "" and d.findings[0]["action"] == ""


def test_hiding_the_banner_lasts_until_the_cause_changes(qapp):
    d, state, _ = make(qapp)
    state["slow"]["interface"] = {"present": False, "name": "Scarlett 2i2 USB", "known": True}
    d.recheck()
    assert spin(qapp, lambda: d.cause == "interface")
    assert d.banner and d.headline == "The Scarlett 2i2 is unplugged"
    d.hideBanner()
    assert not d.banner
    state["slow"]["interface"] = {"present": True, "name": "Scarlett 2i2 USB", "known": True}
    state["slow"]["capture"] = {"found": True, "muted": True, "volume": 1.0}
    d.recheck()
    assert spin(qapp, lambda: d.cause == "input_muted")
    assert d.banner, "a new cause shows again"


def test_fast_facts_from_the_board_and_health_need_no_slow_read(qapp):
    d, state, _ = make(qapp)
    spin(qapp, lambda: d.level == "ok")
    d.bridge.rig.tuning = True
    d.refresh()
    assert d.cause == "tuner" and d.level == "warn" and not d.banner
    d.bridge.rig.tuning = False
    d.health.state["audio"]["xruns"] = 9
    d.health.v["load"] = 0
    d.refresh()
    assert d.cause == "crackles" and d.headline == "Crackles: 9 drops in the last minute"


def test_opening_the_doctor_asks_about_a_silent_input(qapp):
    d, state, _ = make(qapp)
    d.health.v.update(in_peak=-90.0, out_db=-95.0)
    d.refresh()
    assert d.level == "ok", "a quiet guitar is just a quiet room"
    d.setOpen(True)
    assert d.open and d.cause == "input_silent"


def test_the_sound_check_ticks_once_when_the_guitar_is_heard(qapp, tmp_path, monkeypatch):
    heard = []
    d, _, _ = make(qapp, heard=heard.append)
    d.refresh()
    d.refresh()
    assert heard == [-18.0]


def test_simulated_facts_never_tick_the_sound_check(qapp, tmp_path):
    p = tmp_path / "facts.json"
    p.write_text(json.dumps({"engine": "live", "in_peak": -10.0, "out_db": -10.0}))
    heard = []
    Doctor(health=FakeHealth(), bridge=FakeBridge(), slow=lambda *a: {}, fixes={}, interval=0, heard=heard.append,
           overrides=doctor.load_overrides(str(p)))
    assert heard == []


def test_the_real_fixes_never_run_without_a_click(qapp, monkeypatch):
    """default_fixes only builds closures: building the doctor runs no subprocess and restarts nothing."""
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("a fix ran on its own"))

    class B(FakeBridge):
        restart_to = None

        def where(self):
            return (6, 5)
    b = B()
    fx = default_fixes(b, None)
    assert set(fx) == set(doctor.ACTIONS)
    assert b.restart_to is None


def test_restart_comes_back_where_it_was_and_skips_the_pull(qapp):
    emitted = []

    class B(FakeBridge):
        restart_to = None

        def where(self):
            return (6, 5)

        class _restartNow:  # noqa: N801 - the Signal's emit
            @staticmethod
            def emit():
                emitted.append(True)
    b = B()
    words = default_fixes(b, None)["restart"]["run"]()
    assert b.restart_to == (6, 5) and b.restart_pull is False and emitted == [True] and "Restarting" in words


# ------------------------------------------------------------------ QML
def test_doctor_view_reads_the_bridge(qapp):
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    d, state, _ = make(qapp)
    state["slow"]["links"] = {"guitar_in": True, "out": False}
    d.recheck()
    assert spin(qapp, lambda: d.cause == "out_link")
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("doctor", d)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    property string head: doctor.headline
    property bool banner: doctor.banner
    property int checks: doctor.checks.length
    property string stops: doctor.chain.find(c => c.level === "bad") ? doctor.chain.find(c => c.level === "bad").stage : ""
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert obj.property("head") == "The rig isn't patched to the headphones"
    assert obj.property("banner") is True and obj.property("checks") >= 8


def test_onboarding_heard_flag_round_trips(tmp_path, monkeypatch):
    monkeypatch.setenv("GUITARMOOD_ONBOARDING", str(tmp_path / "o.json"))
    onboarding.set_heard(-17.5)
    assert onboarding.flags()["heard"]["in_db"] == -17.5


def test_pw_dump_runs_only_every_full_read_while_closed(qapp):
    fulls = []

    def slow_fn(running, engine, watched, full=True):
        fulls.append(full)
        return {"links": {"guitar_in": True, "out": True},
                **({"capture": {"found": True, "muted": True, "volume": 1.0}} if full else {})}
    d, _, _ = make(qapp, slow=slow_fn)
    assert spin(qapp, lambda: d.cause == "input_muted")
    d._slow_at = 0.0  # due again, the full read isn't
    d._slow_at = None
    d._want_slow(time.monotonic())
    d._read_slow(time.monotonic())
    assert spin(qapp, lambda: len(fulls) == 2 and not d._slow_busy)
    assert fulls == [True, False] and d.cause == "input_muted", "a cheap read keeps the last mixer state"
    d.recheck()
    assert spin(qapp, lambda: len(fulls) == 3)
    assert fulls[-1] is True, "CHECK AGAIN reads everything"


# ---------------------------------------------------------------- today's part in place of the Blood one
def test_the_board_says_when_the_blood_host_or_router_fell_back(qapp):
    d, state, _ = make(qapp)
    assert spin(qapp, lambda: not d._slow_busy) is not False and not d.banner
    state["slow"]["fallback"] = ["host died"]
    d.recheck()
    spin(qapp, lambda: d.cause == "host_fallback")
    assert d.banner and d.level == "warn" and "host blood" in d.fix and "host rigd" in d.fix
    del state["slow"]["fallback"]  # the Blood one plays again
    d.recheck()
    spin(qapp, lambda: not d.cause)
    assert d.cause == "" and not d.banner
    for words, say in (("the Blood router stopped 3 times: the Python router plays", "open it"), ("the Blood router isn't built: the Python router plays", "router blood")):
        d.bridge.status["routerWarning"] = words
        d.refresh()
        assert d.cause == "router_fallback" and d.banner and say in d.fix
    d.hideBanner()
    assert not d.banner


def test_the_host_that_plays_is_told_from_its_own_command_line(tmp_path):
    from types import SimpleNamespace as N
    from guitarmood.doctor_bridge import host_fallback
    rust, blood = tmp_path / "release/rigd", tmp_path / "blood/rigd"
    (tmp_path / "7").mkdir()
    runs = tmp_path / "7/cmdline"
    qr = N(rig_host=N(HOST="blood"), rigd_state=lambda: {"pid": 7}, RIGD_BIN=rust, BLOOD_RIGD_BIN=blood)
    runs.write_bytes(f"{rust}\0run\0c.json\0".encode())
    assert host_fallback(qr, tmp_path) == "host missing"
    blood.parent.mkdir()
    blood.write_text("")
    blood.chmod(0o755)
    assert host_fallback(qr, tmp_path) == "host died"
    qr.rig_host.HOST = "rigd"  # today's was chosen
    assert host_fallback(qr, tmp_path) == ""
    qr.rig_host.HOST = "blood"
    runs.write_bytes(f"{blood}\0run\0c.json\0".encode())
    assert host_fallback(qr, tmp_path) == ""
    qr.rigd_state = lambda: None
    assert host_fallback(qr, tmp_path) == ""
