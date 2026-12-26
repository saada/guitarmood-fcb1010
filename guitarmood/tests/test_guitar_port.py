"""The guitar's way into the rig (D97): the interface's raw capture channel, found by its PipeWire
properties, ahead of the UCM split source that adds a quantum; the split when the raw port isn't there."""

import importlib.util
import xml.etree.ElementTree as ET

import pytest

from guitarmood.board import qr, t3k

INPUT = t3k.AUDIO["audioInputDeviceName"]


def node(id_, **props):
    return {"id": id_, "type": "PipeWire:Interface:Node", "info": {"props": props}}


def port(id_, node_id, name, channel, direction="out"):
    return {"id": id_, "type": "PipeWire:Interface:Port",
            "info": {"props": {"node.id": node_id, "port.name": name, "audio.channel": channel, "port.direction": direction}}}


def scarlett(split=True):
    """pw-dump's objects for a Scarlett 2i2 under the UCM HiFi profile (the shape this laptop shows)."""
    src = {"node.description": INPUT, "media.class": "Audio/Source", "node.name": "alsa_input.usb-X.HiFi__Mic2__source"}
    if split:
        src |= {"api.alsa.split.name": "alsa_input.hw_USB_0", "api.alsa.split.position": "[AUX1]"}
    return [
        node(82, **{"node.name": "alsa_input.hw_USB_0", "node.description": "Scarlett 2i2 3rd Gen 0",
                    "media.class": "Audio/Source/Internal", "api.alsa.split.parent": True}),
        port(81, 82, "capture_AUX0", "AUX0"), port(193, 82, "capture_AUX1", "AUX1"),
        node(86, **src), port(69, 86, "capture_MONO", "MONO"),
        node(87, **{"node.description": "Scarlett 2i2 3rd Gen Input 1 Mic/Inst/Line", "media.class": "Audio/Source",
                    "api.alsa.split.name": "alsa_input.hw_USB_0", "api.alsa.split.position": "[AUX0]"}),
    ]


def test_the_raw_channel_comes_first_then_the_split(monkeypatch):
    monkeypatch.delenv("RIG_GUITAR", raising=False)
    assert qr.guitar_ports(scarlett()) == [("Scarlett 2i2 3rd Gen 0", "capture_AUX1"), qr.GUITAR]
    assert "raw capture port" in qr.say_guitar(qr.guitar_ports(scarlett()))


@pytest.mark.parametrize("objects", [[], scarlett(split=False), [o for o in scarlett() if o["id"] != 193],
                                     [o for o in scarlett() if o["id"] != 82]])
def test_no_raw_port_means_the_split_as_before(objects, monkeypatch):
    """No PipeWire, a profile with no split (Pro Audio), the channel's port or the parent missing."""
    monkeypatch.delenv("RIG_GUITAR", raising=False)
    assert qr.guitar_ports(objects) == [qr.GUITAR]
    assert "wasn't found" in qr.say_guitar([qr.GUITAR])


def test_rig_guitar_split_keeps_the_split(monkeypatch):
    monkeypatch.setenv("RIG_GUITAR", "split")
    assert qr.guitar_ports(scarlett()) == [qr.GUITAR]


def test_the_input_1_channel_is_never_taken(monkeypatch):
    """The mic on Input 1 shares the parent: only the guitar input's own channel is linked."""
    monkeypatch.delenv("RIG_GUITAR", raising=False)
    assert qr.raw_guitar_port(scarlett())[1] == "capture_AUX1"


def test_the_qtractor_session_takes_the_port_it_is_given():
    raw = ("Scarlett 2i2 3rd Gen 0", "capture_AUX1")
    for guitar, want in ((None, qr.GUITAR), (raw, raw)):
        xml = qr.session_xml(tails={}) if guitar is None else qr.session_xml(tails={}, guitar=guitar)
        root = ET.fromstring(xml.split("\n", 2)[2])
        bus = next(b for b in root.iter("audio-bus") if b.get("name") == "Guitar In")
        got = [(c.findtext("client"), c.findtext("port")) for c in bus.iter("connect")]
        assert got == [want]
        assert f"|{want[0]}|{want[1]}" in xml  # the Heavy track's Guitar insert returns from it too


def test_rigd_config_lists_raw_then_split(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("rigd_export", qr.RIG_HOST_DIR / "export.py")
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    raw = ("Scarlett 2i2 3rd Gen 0", "capture_AUX1")
    monkeypatch.setattr(export.qr, "build_tails", lambda: {})
    monkeypatch.setattr(export.qr, "tone3000_state", lambda midi_map, scene: b"state")
    cfg = export.config(tmp_path, guitar=[raw, qr.GUITAR])
    assert cfg["guitar_ports"] == ["Scarlett 2i2 3rd Gen 0:capture_AUX1", ":".join(qr.GUITAR)]
    assert cfg["guitar_port"] == cfg["guitar_ports"][0]


def test_who_plays_a_downshift_is_tone3000_unless_the_owner_says_rigd(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("rigd_export", qr.RIG_HOST_DIR / "export.py")
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    rh = export.rig_host
    monkeypatch.setattr(rh, "DOWNSHIFT_FILE", tmp_path / "downshift")
    monkeypatch.delenv("RIG_DOWNSHIFT", raising=False)
    assert rh.downshift() == "tone3000"
    (tmp_path / "downshift").write_text("rigd\n")
    assert rh.downshift() == "rigd"
    monkeypatch.setenv("RIG_DOWNSHIFT", "something else")  # rigd's config parser would refuse an unknown word
    assert rh.downshift() == "tone3000"
