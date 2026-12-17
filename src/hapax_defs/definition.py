"""Squarp Hapax instrument definition: model, validator, emitter.

Written against Squarp's annotated template (squarp.net/hapax/instr_def/
template.txt, last modified 2026-09-22, HapaxOS 3.21). That file is the grammar
authority; every rule below cites the template line it enforces. ``None`` means
``NULL`` ("don't overwrite the track's current setting").

It replaces an older converter of mine that predated HapaxOS 3.x: that one had
no POLYAT/AFTR, no USBD1-16 / USBH1-16 virtual ports, capped drum rows at 8,
and wrote DEFAULT= on AUTOMATION lines (not in the spec).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- vocabulary (template lines 15-35) --------------------------------------- #
TYPES = ("POLY", "DRUM", "MPE", "POLYAT", "AFTR")
_VPORTS = tuple(f"USB{side}{i}" for side in "DH" for i in range(1, 17))
_CV = tuple(f"{p}{i}" for p in ("CVG", "CV", "G") for i in range(1, 5))
OUT_PORTS = ("A", "B", "C", "D", "USBD", "USBH", *_CV, *_VPORTS)
IN_PORTS = ("NONE", "ALLACTIVE", "A", "B", "USBH", "USBD", "CVG", *_VPORTS)
MIDI_OUT_PORTS = ("A", "B", "C", "D", "USBD", "USBH", *_VPORTS)
MAXRATES = (192, 96, 64, 48, 32, 24, 16, 12, 8, 6, 4, 3, 2, 1)
DRUM_CV_CHANNELS = tuple(f"{p}{i}" for p in ("G", "CV", "CVG") for i in range(1, 5))
ASSIGN_TYPES = ("CC", "PB", "AT", "CV", "NRPN")
AUTOMATION_TYPES = ("CC", "PB", "AT", "CV", "NRPN")

MAX_PC_NAMES = 128          # template line 54
MAX_AUTOMATION_LANES = 64   # template line 108
NAME_RE = re.compile(r"^[A-Za-z0-9 _+\-]*$")   # template line 3
VOLTAGE_RE = re.compile(r"^-?\d+(\.\d+)?V$")

SECTIONS = ("DRUMLANES", "PC", "CC", "CC_PAIR", "NRPN", "ASSIGN", "AUTOMATION", "COMMENT")


@dataclass(frozen=True)
class Issue:
    severity: str          # "error" | "warning"
    where: str             # e.g. "CC[3]" or "OUTPORT"
    message: str
    line: int | None = None

    def to_dict(self) -> dict:
        return {"severity": self.severity, "where": self.where, "message": self.message,
                "line": self.line}


# --- entries ------------------------------------------------------------------ #
@dataclass
class DrumLane:
    row: int
    trig: int | None = None
    chan: int | str | None = None      # 1-16, Gx / CVx / CVGx, or NULL
    note: int | None = None
    name: str | None = None

    def emit(self) -> str:
        return f"{self.row}:{_n(self.trig)}:{_n(self.chan)}:{_n(self.note)} {_n(self.name)}"


@dataclass
class ProgramChange:
    number: int                       # 1-128
    name: str
    msb: int | None = None
    lsb: int | None = None
    bank: bool = False                # emit the PC:MSB:LSB form

    def emit(self) -> str:
        if self.bank or self.msb is not None or self.lsb is not None:
            return f"{self.number}:{_n(self.msb)}:{_n(self.lsb)} {self.name}"
        return f"{self.number} {self.name}"


@dataclass
class ControlChange:
    number: int                       # 0-119 is the range the Hapax sends on
    name: str
    default: int | None = None

    def emit(self) -> str:
        dflt = f":DEFAULT={self.default}" if self.default is not None else ""
        return f"{self.number}{dflt} {self.name}"


@dataclass
class CCPair:
    msb: int
    lsb: int
    name: str
    default: int | None = None

    def emit(self) -> str:
        dflt = f":DEFAULT={self.default}" if self.default is not None else ""
        return f"{self.msb}:{self.lsb}{dflt} {self.name}"


@dataclass
class Nrpn:
    lsb: int
    depth: int                        # 7 or 14
    name: str
    msb: int | None = None            # None = omitted (":2000:7 NAME")
    default: int | None = None

    def emit(self) -> str:
        dflt = f":DEFAULT={self.default}" if self.default is not None else ""
        msb = "" if self.msb is None else str(self.msb)
        return f"{msb}:{self.lsb}:{self.depth}{dflt} {self.name}"


@dataclass
class Assign:
    pot: int                          # 1-8
    type: str | None                  # CC PB AT CV NRPN, None = NULL
    value: str | None = None          # "74", "2", "1:2:14"
    default: str | None = None        # "64", "8192", "-4.25V"

    def emit(self) -> str:
        if self.type is None:
            return f"{self.pot} NULL"
        body = self.type if self.value is None or self.type in ("PB", "AT") \
            else f"{self.type}:{self.value}"
        dflt = f" DEFAULT={self.default}" if self.default is not None \
            and self.type not in ("PB", "AT") else ""
        return f"{self.pot} {body}{dflt}"


@dataclass
class Automation:
    type: str
    value: str | None = None

    def emit(self) -> str:
        if self.type in ("PB", "AT") or self.value is None:
            return self.type
        return f"{self.type}:{self.value}"


def _n(v) -> str:
    return "NULL" if v is None else str(v)


# --- the definition ----------------------------------------------------------- #
@dataclass
class Definition:
    trackname: str | None = None
    type: str | None = None
    outport: str | None = None
    outchan: int | None = None
    inport: str | None = None
    inchan: int | str | None = None   # 1-16 or "ALL"
    maxrate: int | None = None
    drumlanes: list[DrumLane] = field(default_factory=list)
    pc: list[ProgramChange] = field(default_factory=list)
    cc: list[ControlChange] = field(default_factory=list)
    cc_pair: list[CCPair] = field(default_factory=list)
    nrpn: list[Nrpn] = field(default_factory=list)
    assign: list[Assign] = field(default_factory=list)
    automation: list[Automation] = field(default_factory=list)
    comment: str = ""

    # -- emit ------------------------------------------------------------- #
    def emit(self, header_comment: str | None = None) -> str:
        """Canonical text. Every header key and every section is written, in
        template order, so the file is self-describing and diffs are stable."""
        out: list[str] = []
        if header_comment:
            out += [f"# {line}".rstrip() for line in header_comment.splitlines()]
        out += [
            "VERSION 1",
            f"TRACKNAME {_n(self.trackname)}",
            f"TYPE {_n(self.type)}",
            f"OUTPORT {_n(self.outport)}",
            f"OUTCHAN {_n(self.outchan)}",
            f"INPORT {_n(self.inport)}",
            f"INCHAN {_n(self.inchan)}",
            f"MAXRATE {_n(self.maxrate)}",
            "",
        ]
        for section, entries in (("DRUMLANES", self.drumlanes), ("PC", self.pc),
                                 ("CC", self.cc), ("CC_PAIR", self.cc_pair),
                                 ("NRPN", self.nrpn), ("ASSIGN", self.assign),
                                 ("AUTOMATION", self.automation)):
            out.append(f"[{section}]")
            out += [e.emit() for e in entries]
            out += [f"[/{section}]", ""]
        out.append("[COMMENT]")
        if self.comment:
            out += self.comment.splitlines()
        out.append("[/COMMENT]")
        return "\n".join(out) + "\n"

    # -- validate --------------------------------------------------------- #
    def validate(self) -> list[Issue]:
        issues: list[Issue] = []

        def err(where, msg):
            issues.append(Issue("error", where, msg))

        def warn(where, msg):
            issues.append(Issue("warning", where, msg))

        def name_ok(where, name):
            # The template allows A-Z a-z 0-9 space _ + -, but Squarp's own
            # Circuit Tracks example uses '.', so the Hapax tolerates more:
            # a warning, not an error. Our generated names stay in-spec.
            if name is not None and not NAME_RE.match(name):
                warn(where, f"name {name!r} has characters outside A-Z a-z 0-9 space _ + -")

        name_ok("TRACKNAME", self.trackname)
        if self.type is not None and self.type not in TYPES:
            err("TYPE", f"must be one of {', '.join(TYPES)} or NULL")
        if self.outport is not None and self.outport not in OUT_PORTS:
            err("OUTPORT", f"{self.outport!r} is not a Hapax output port")
        if self.outchan is not None:
            if not 1 <= self.outchan <= 16:
                err("OUTCHAN", "must be 1-16")
            elif self.outport is not None and self.outport not in MIDI_OUT_PORTS:
                warn("OUTCHAN", "ignored: OUTPORT is not a MIDI port")
        if self.inport is not None and self.inport not in IN_PORTS:
            err("INPORT", f"{self.inport!r} is not a Hapax input port")
        if self.inchan is not None and self.inchan != "ALL":
            if not isinstance(self.inchan, int) or not 1 <= self.inchan <= 16:
                err("INCHAN", "must be 1-16, ALL or NULL")
        if self.maxrate is not None and self.maxrate not in MAXRATES:
            err("MAXRATE", f"must be one of {', '.join(map(str, MAXRATES))} or NULL")

        rows = set()
        for i, d in enumerate(self.drumlanes):
            w = f"DRUMLANES[{i}]"
            if not 1 <= d.row <= 16:
                err(w, "ROW must be 1-16")
            if d.row in rows:
                err(w, f"ROW {d.row} is defined twice")
            rows.add(d.row)
            if d.trig is not None and not 0 <= d.trig <= 127:
                err(w, "TRIG must be 0-127 or NULL")
            if d.chan is not None and not (
                    (isinstance(d.chan, int) and 1 <= d.chan <= 16) or d.chan in DRUM_CV_CHANNELS):
                err(w, "CHAN must be 1-16, Gx, CVx, CVGx (x 1-4) or NULL")
            if d.note is not None and not 0 <= d.note <= 127:
                err(w, "NOTENUMBER must be 0-127 or NULL")
            name_ok(w, d.name)
        if self.drumlanes and self.type not in (None, "DRUM"):
            warn("DRUMLANES", "discarded by the Hapax unless TYPE is DRUM")

        if len(self.pc) > MAX_PC_NAMES:
            err("PC", f"at most {MAX_PC_NAMES} PC names")
        for i, p in enumerate(self.pc):
            w = f"PC[{i}]"
            if not 1 <= p.number <= 128:
                err(w, "PC must be 1-128")
            for part, v in (("MSB", p.msb), ("LSB", p.lsb)):
                if v is not None and not 0 <= v <= 127:
                    err(w, f"{part} must be 0-127 or NULL")
            name_ok(w, p.name)

        for i, c in enumerate(self.cc):
            w = f"CC[{i}]"
            if not 0 <= c.number <= 127:
                err(w, "CC number must be 0-127")
            elif c.number > 119:
                warn(w, "CC 120-127 are channel-mode messages; pots and lanes accept 0-119")
            if c.default is not None and not 0 <= c.default <= 127:
                err(w, "DEFAULT must be 0-127")
            name_ok(w, c.name)

        for i, c in enumerate(self.cc_pair):
            w = f"CC_PAIR[{i}]"
            for part, v in (("MSB", c.msb), ("LSB", c.lsb)):
                if not 0 <= v <= 127:
                    err(w, f"{part} must be 0-127")
            if c.default is not None and not 0 <= c.default <= 16383:
                err(w, "DEFAULT must be 0-16383")
            name_ok(w, c.name)

        for i, n in enumerate(self.nrpn):
            w = f"NRPN[{i}]"
            issues += _nrpn_issues(w, n.msb, n.lsb, n.depth, n.default)
            name_ok(w, n.name)

        pots = set()
        for i, a in enumerate(self.assign):
            w = f"ASSIGN[{i}]"
            if not 1 <= a.pot <= 8:
                err(w, "POT_NUMBER must be 1-8")
            if a.pot in pots:
                err(w, f"pot {a.pot} is assigned twice")
            pots.add(a.pot)
            if a.type is None:
                continue
            if a.type not in ASSIGN_TYPES:
                err(w, f"TYPE must be one of {', '.join(ASSIGN_TYPES)} or NULL")
                continue
            issues += _value_issues(w, a.type, a.value)
            issues += _assign_default_issues(w, a)

        if len(self.automation) > MAX_AUTOMATION_LANES:
            err("AUTOMATION", f"at most {MAX_AUTOMATION_LANES} lanes")
        for i, a in enumerate(self.automation):
            w = f"AUTOMATION[{i}]"
            if a.type not in AUTOMATION_TYPES:
                err(w, f"TYPE must be one of {', '.join(AUTOMATION_TYPES)}")
                continue
            issues += _value_issues(w, a.type, a.value)

        for line in self.comment.splitlines():
            if not NAME_RE.match(line):
                warn("COMMENT", f"line {line!r} has characters the Hapax may not display")
        return issues

    @property
    def ok(self) -> bool:
        return not any(i.severity == "error" for i in self.validate())


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _nrpn_issues(w, msb, lsb, depth, default) -> list[Issue]:
    out = []
    if depth not in (7, 14):
        out.append(Issue("error", w, "DEPTH must be 7 or 14"))
    if msb is not None and not 0 <= msb <= 127:
        out.append(Issue("error", w, "MSB must be 0-127"))
    if msb in (None, 0):
        if not 0 <= lsb <= 16383:
            out.append(Issue("error", w, "LSB must be 0-16383 when MSB is 0 or omitted"))
    elif not 0 <= lsb <= 127:
        out.append(Issue("error", w, "LSB must be 0-127 (only MSB 0/omitted allows more)"))
    if default is not None:
        top = 127 if depth == 7 else 16383
        if not 0 <= default <= top:
            out.append(Issue("error", w, f"DEFAULT must be 0-{top} for a {depth}-bit NRPN"))
    return out


def _value_issues(w, typ, value) -> list[Issue]:
    if typ in ("PB", "AT"):
        return []
    if typ == "CC":
        v = _int(value)
        return [] if v is not None and 0 <= v <= 119 else \
            [Issue("error", w, "CC value must be 0-119")]
    if typ == "CV":
        v = _int(value)
        return [] if v is not None and 1 <= v <= 4 else [Issue("error", w, "CV must be 1-4")]
    parts = (value or "").split(":")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return [Issue("error", w, "NRPN value must be MSB:LSB:DEPTH")]
    msb, lsb, depth = map(int, parts)
    out = [] if 0 <= msb <= 127 and 0 <= lsb <= 127 else \
        [Issue("error", w, "NRPN MSB and LSB must be 0-127 here")]
    if depth not in (7, 14):
        out.append(Issue("error", w, "NRPN DEPTH must be 7 or 14"))
    return out


def _assign_default_issues(w, a: Assign) -> list[Issue]:
    d = a.default
    if d is None or a.type in ("PB", "AT"):
        return [Issue("warning", w, "DEFAULT is ignored for PB and AT")] \
            if d is not None else []
    if a.type == "CV":
        if VOLTAGE_RE.match(d):
            volts = float(d[:-1])
            return [] if -5.0 <= volts <= 5.0 else [Issue("error", w, "CV voltage must be -5V..5V")]
        v = _int(d)
        return [] if v is not None and 0 <= v <= 65535 else \
            [Issue("error", w, "CV DEFAULT must be 0-65535 or a voltage like 1.7V")]
    v = _int(d)
    top = 127
    if a.type == "NRPN" and a.value and a.value.endswith(":14"):
        top = 16383
    return [] if v is not None and 0 <= v <= top else \
        [Issue("error", w, f"DEFAULT must be 0-{top}")]
