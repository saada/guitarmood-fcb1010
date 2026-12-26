"""The Blood router's switch and its lines (blood_router.py). The program itself: blood/router/side/shim.py."""

import sys

import pytest

from guitarmood.engine import qr

router = qr.fcb_router


@pytest.mark.parametrize("value", [None, "", "python", "1"])
def test_off_is_the_python_router_and_loads_nothing_new(monkeypatch, value):
    monkeypatch.delitem(sys.modules, "blood_router", raising=False)
    monkeypatch.delenv("FCB_ROUTER", raising=False) if value is None else monkeypatch.setenv("FCB_ROUTER", value)
    assert router.router_class() is router.Router and "blood_router" not in sys.modules


def test_on_is_the_blood_router(monkeypatch):
    monkeypatch.setenv("FCB_ROUTER", "blood")
    assert router.router_class().__name__ == "BloodRouter" and issubclass(router.router_class(), router.Router)


def test_a_router_that_takes_over_knows_where_the_rig_stands(monkeypatch):
    import blood_router as br
    table = router.Table({(2, 3): [("pc", 0, 5)]}, fx={"5": {"scenes": [{"delay": False, "mod": False}] * 2, "boost": False}})
    r = br.BloodRouter(table=table, watch=False)
    r._pedal = lambda action: ("shorts", f"did {action}")
    heard = []
    r.on_events = lambda addr, events: heard.append((addr, events))
    for line in ["event 2,3|pc 0 5;cc 0 81 0", "event 2,9|cc 11 40 127", "event -|c14 0 7 0;volume 0 -", "event 9,1|shorts press play"]:
        r._heard(line)
    assert heard[0] == ((2, 3), [("pc", 0, 5), ("cc", 0, 81, 0)]) and heard[2] == (None, [("c14", 0, 7, 0), ("volume", 0, None)])
    assert heard[3] == ((9, 1), [("shorts", "did play")])
    assert r._state_lines() == ["played pc 0 5;cc 11 110 0;cc 11 40 127;cc 11 20 0;cc 0 81 0", "preset_bank 2", "volume 0 0"]
