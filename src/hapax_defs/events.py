"""Best-effort MQTT event emission for downstream consumers.

A rendered definition publishes ``hapax/defs/DefinitionRendered`` with
``{device, map_id, sha256}`` so a downstream tool (for example a project manager)
can attach the generated definition to a project.

**Opt-in and non-fatal by design.** Nothing is published unless
``HAPAX_DEFS_MQTT_BROKER`` is set, so tests, CI and the deploy gates stay silent
until a broker is wired; and a broker/network failure is swallowed (logged, a
metric bumped) — an event must never break a render. This keeps the service
stateless and its request path safe.
"""
from __future__ import annotations

import json
import logging
import os

from prometheus_client import Counter

log = logging.getLogger(__name__)

TOPIC = "hapax/defs/DefinitionRendered"
EVENTS = Counter("hapax_defs_events_total", "Definition events emitted by outcome.",
                 ["event", "outcome"])


def _broker() -> tuple[str, int] | None:
    """Parse ``HAPAX_DEFS_MQTT_BROKER`` (``host`` or ``host:port``); None if unset."""
    raw = os.environ.get("HAPAX_DEFS_MQTT_BROKER", "").strip()
    if not raw:
        return None
    host, _, port = raw.partition(":")
    if not host:
        return None
    return host, int(port) if port.isdigit() else 1883


def _publish_single(topic: str, payload: str, host: str, port: int) -> None:  # pragma: no cover
    """The actual network publish (import lazily, monkeypatched in tests)."""
    import paho.mqtt.publish as publish

    publish.single(topic, payload, hostname=host, port=port, qos=1, keepalive=10,
                   client_id=os.environ.get("HAPAX_DEFS_MQTT_CLIENT_ID", "hapax-defs"))


def definition_rendered(device: str, sha256: str, map_id: str | None = None) -> bool:
    """Publish ``hapax/defs/DefinitionRendered`` ``{device, map_id, sha256}``.

    Returns True if published, False if disabled (no broker) or on any failure.
    Never raises: emission is best-effort and must not break a render.
    """
    target = _broker()
    if target is None:
        EVENTS.labels("DefinitionRendered", "disabled").inc()
        return False
    payload = json.dumps({"device": device, "map_id": map_id, "sha256": sha256})
    try:
        _publish_single(TOPIC, payload, *target)
    except Exception as exc:  # best-effort: never propagate into the request path
        EVENTS.labels("DefinitionRendered", "error").inc()
        log.warning("MQTT publish of %s to %s failed: %s", TOPIC, target, exc)
        return False
    EVENTS.labels("DefinitionRendered", "published").inc()
    return True
