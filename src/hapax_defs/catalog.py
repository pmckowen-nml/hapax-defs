"""Device catalog: midi.guide CSVs (+ our own device files) -> Definitions.

Data is vendored at a pinned commit under ``data/`` (see scripts/update_data.py
and data/SOURCES.md), not fetched at runtime, so the service is stateless and
its output is reproducible.

* midi.guide / pencilresearch/midi, CC-BY-SA-4.0. Generated definitions
  credit it in [COMMENT] and are CC-BY-SA as derived data.
* endlesscoil/hapax-instruments, CC0. Ready-made community definitions,
  served as-is and used as parser round-trip fixtures.
* data/devices/*.csv (optional): local device files in the midi.guide column
  format, for gear missing upstream. They override upstream for the same device.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from .definition import CCPair, ControlChange, Definition, Nrpn

MIDI_GUIDE_COMMIT = "809da9bcd810a7a8d2b8ddf55cc734a404e583f4"
_NAME_BAD = re.compile(r"[^A-Za-z0-9 _+\-]")


def hapax_name(text: str, limit: int = 24) -> str:
    """Squarp names allow A-Z a-z 0-9 space _ + -. Keep the rest readable."""
    cleaned = _NAME_BAD.sub(" ", text.replace("&", "+").replace("/", "-"))
    return re.sub(r"\s+", " ", cleaned).strip()[:limit].strip() or "PARAM"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@dataclass(frozen=True)
class Device:
    manufacturer: str
    name: str
    path: Path
    source: str             # "midi.guide" | "local"

    @property
    def id(self) -> str:
        return f"{slug(self.manufacturer)}/{slug(self.name)}"


def _int(v: str | None) -> int | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return int(float(v))
    except ValueError:
        return None


class Catalog:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self._devices: dict[str, Device] = {}
        for source, root in (("midi.guide", self.data_dir / "midi-guide"),
                             ("local", self.data_dir / "devices")):
            if not root.exists():
                continue
            for path in sorted(root.rglob("*.csv")):
                if path.name == "template.csv":
                    continue
                manufacturer = path.parent.name if source == "midi.guide" else ""
                with path.open(newline="", encoding="utf-8") as fh:
                    first = next(csv.DictReader(fh), None)
                if first:
                    manufacturer = first.get("manufacturer") or manufacturer
                    name = first.get("device") or path.stem
                else:
                    name = path.stem
                dev = Device(manufacturer, name, path, source)
                # our own files override upstream for the same device id
                if dev.id not in self._devices or source == "local":
                    self._devices[dev.id] = dev

    def __len__(self) -> int:
        return len(self._devices)

    def search(self, q: str | None = None, limit: int = 50) -> list[Device]:
        devs = sorted(self._devices.values(), key=lambda d: d.id)
        if q:
            ql = q.lower()
            devs = [d for d in devs if ql in d.id or ql in f"{d.manufacturer} {d.name}".lower()]
        return devs[:limit]

    def get(self, device_id: str) -> Device | None:
        return self._devices.get(device_id)

    def definition(self, device_id: str, **header) -> Definition:
        """Build a Definition for one device. ``header`` sets OUTPORT/OUTCHAN/TYPE
        etc.; the rest comes from the device file."""
        dev = self._devices.get(device_id)
        if dev is None:
            raise KeyError(device_id)
        d = Definition(trackname=hapax_name(dev.name, 16), **header)
        seen_cc: set[int] = set()
        seen_pair: set[tuple[int, int]] = set()
        seen_nrpn: set[tuple[int | None, int]] = set()
        with dev.path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                name = hapax_name(row.get("parameter_name") or "")
                msb, lsb = _int(row.get("cc_msb")), _int(row.get("cc_lsb"))
                nmsb, nlsb = _int(row.get("nrpn_msb")), _int(row.get("nrpn_lsb"))
                if msb is not None and lsb is not None:
                    if (msb, lsb) not in seen_pair and 0 <= msb <= 127 and 0 <= lsb <= 127:
                        seen_pair.add((msb, lsb))
                        d.cc_pair.append(CCPair(msb, lsb, name, _int(row.get("cc_default_value"))))
                elif msb is not None:
                    if msb not in seen_cc and 0 <= msb <= 119:
                        seen_cc.add(msb)
                        dflt = _int(row.get("cc_default_value"))
                        d.cc.append(ControlChange(msb, name, dflt if dflt is not None
                                                  and 0 <= dflt <= 127 else None))
                if nlsb is not None:
                    top = _int(row.get("nrpn_max_value")) or 127
                    depth = 14 if top > 127 else 7
                    key = (nmsb, nlsb)
                    if key not in seen_nrpn:
                        seen_nrpn.add(key)
                        dflt = _int(row.get("nrpn_default_value"))
                        if dflt is not None and not 0 <= dflt <= (127 if depth == 7 else 16383):
                            dflt = None
                        d.nrpn.append(Nrpn(lsb=nlsb, depth=depth, name=name, msb=nmsb,
                                           default=dflt))
        source = ("midi.guide (CC-BY-SA-4.0) " + MIDI_GUIDE_COMMIT[:7]
                  if dev.source == "midi.guide" else "local device file")
        d.comment = f"{hapax_name(dev.manufacturer, 40)} {hapax_name(dev.name, 40)}\n" \
                    f"Generated by hapax-defs from {hapax_name(source, 60)}"
        return d
