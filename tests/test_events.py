"""MQTT DefinitionRendered event (item 2) + update_data pin-bump (item 4)."""
import importlib.util
import json
from pathlib import Path

from hapax_defs import events, service

_UD = Path(__file__).resolve().parents[1] / "scripts" / "update_data.py"


def _load_update_data():
    spec = importlib.util.spec_from_file_location("update_data", _UD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- item 2: the DefinitionRendered event --------------------------------------

def test_event_disabled_without_broker(monkeypatch):
    monkeypatch.delenv("HAPAX_DEFS_MQTT_BROKER", raising=False)
    assert events.definition_rendered("sequential/prophet-6", "abc", map_id="m1") is False


def test_event_publishes_when_broker_set(monkeypatch):
    monkeypatch.setenv("HAPAX_DEFS_MQTT_BROKER", "broker.local:1884")
    captured = {}
    monkeypatch.setattr(events, "_publish_single",
                        lambda topic, payload, host, port: captured.update(
                            topic=topic, payload=payload, host=host, port=port))
    assert events.definition_rendered("sequential/prophet-6", "sha123", map_id="map-9") is True
    assert captured["topic"] == events.TOPIC == "hapax/defs/DefinitionRendered"
    assert captured["host"] == "broker.local" and captured["port"] == 1884
    assert json.loads(captured["payload"]) == {
        "device": "sequential/prophet-6", "map_id": "map-9", "sha256": "sha123"}


def test_event_defaults_port_and_swallows_errors(monkeypatch):
    monkeypatch.setenv("HAPAX_DEFS_MQTT_BROKER", "broker.local")  # no port -> 1883
    captured = {}
    monkeypatch.setattr(events, "_publish_single",
                        lambda topic, payload, host, port: captured.update(port=port))
    assert events.definition_rendered("d", "s") is True and captured["port"] == 1883

    def boom(*a, **k):
        raise OSError("connection refused")
    monkeypatch.setattr(events, "_publish_single", boom)
    assert events.definition_rendered("d", "s") is False  # best-effort: never raises


def test_service_render_emits_event_with_map_id(monkeypatch):
    calls = []
    monkeypatch.setattr(service.events, "definition_rendered",
                        lambda **kw: calls.append(kw) or True)
    parsed = service.parse_text("VERSION 1\n[CC]\n74 CUTOFF\n[/CC]\n")["definition"]
    out = service.render(parsed, map_id="map-x")
    assert calls and calls[0]["map_id"] == "map-x" and calls[0]["sha256"] == out["sha256"]


def test_service_device_definition_emits_event(monkeypatch):
    calls = []
    monkeypatch.setattr(service.events, "definition_rendered",
                        lambda **kw: calls.append(kw) or True)
    out = service.device_definition("sequential/prophet-6", outport="A", outchan=1, map_id="mm")
    assert calls and calls[0]["device"] == "sequential/prophet-6"
    assert calls[0]["map_id"] == "mm" and calls[0]["sha256"] == out["sha256"]


# --- item 4: update_data.py --latest pin bump ----------------------------------

def test_bump_pin_rewrites_when_upstream_moved(tmp_path, monkeypatch):
    mod = _load_update_data()
    f = tmp_path / "update_data.py"
    f.write_text('MIDI_GUIDE = ("r", "aaaa1111")\n')
    monkeypatch.setattr(mod, "resolve_head", lambda repo: "bbbb2222")
    assert mod.bump_pin("MIDI_GUIDE", "r", "aaaa1111", path=f) == "bbbb2222"
    text = f.read_text()
    assert '"bbbb2222"' in text and '"aaaa1111"' not in text


def test_bump_pin_noop_when_unchanged(tmp_path, monkeypatch):
    mod = _load_update_data()
    f = tmp_path / "update_data.py"
    original = 'X = ("r", "aaaa1111")\n'
    f.write_text(original)
    monkeypatch.setattr(mod, "resolve_head", lambda repo: "aaaa1111")
    assert mod.bump_pin("X", "r", "aaaa1111", path=f) == "aaaa1111"
    assert f.read_text() == original


def test_bump_pin_keeps_pin_on_lookup_failure(tmp_path, monkeypatch):
    mod = _load_update_data()
    f = tmp_path / "update_data.py"
    original = 'X = ("r", "aaaa1111")\n'
    f.write_text(original)

    def boom(repo):
        raise RuntimeError("no network")
    monkeypatch.setattr(mod, "resolve_head", boom)
    assert mod.bump_pin("X", "r", "aaaa1111", path=f) == "aaaa1111"
    assert f.read_text() == original
