"""Parse Hapax instrument definition text into a ``Definition`` plus issues.

Tolerant by design: a bad line becomes an ``Issue`` with its line number and
parsing continues, so the API can report every problem in one pass (the
community validators stop at the first). Syntax per Squarp's template; see
definition.py.
"""
from __future__ import annotations

import re
from dataclasses import replace

from .definition import (
    SECTIONS,
    Assign,
    Automation,
    CCPair,
    ControlChange,
    Definition,
    DrumLane,
    Issue,
    Nrpn,
    ProgramChange,
)

_DEFAULT = re.compile(r"^DEFAULT=(\S+)$", re.IGNORECASE)
_HEADER_KEYS = ("VERSION", "TRACKNAME", "TYPE", "OUTPORT", "OUTCHAN", "INPORT", "INCHAN",
                "MAXRATE")


class ParseError(ValueError):
    pass


def _null(tok: str | None):
    return None if tok is None or tok.upper() == "NULL" or tok == "" else tok


def _int_or_null(tok: str | None, what: str) -> int | None:
    tok = _null(tok)
    if tok is None:
        return None
    try:
        return int(tok)
    except ValueError as exc:
        raise ParseError(f"{what} {tok!r} is not a number") from exc


def _split_first(body: str) -> tuple[str, str]:
    parts = body.split(None, 1)
    return parts[0], (parts[1].strip() if len(parts) > 1 else "")


def _entry(section: str, body: str, warn=lambda msg: None):
    head, name = _split_first(body)
    if section == "DRUMLANES":
        f = head.split(":")
        if len(f) != 4:
            raise ParseError("expected ROW:TRIG:CHAN:NOTENUMBER NAME")
        chan = _null(f[2])
        if chan is not None and chan.isdigit():
            chan = int(chan)
        return DrumLane(row=_int_or_null(f[0], "ROW") or 0, trig=_int_or_null(f[1], "TRIG"),
                        chan=chan, note=_int_or_null(f[3], "NOTENUMBER"), name=_null(name))
    if section == "PC":
        f = head.split(":")
        if len(f) == 1:
            return ProgramChange(_int_or_null(f[0], "PC") or 0, name)
        if len(f) == 3:
            return ProgramChange(_int_or_null(f[0], "PC") or 0, name,
                                 msb=_int_or_null(f[1], "MSB"), lsb=_int_or_null(f[2], "LSB"),
                                 bank=True)
        raise ParseError("expected PC NAME or PC:MSB:LSB NAME")
    if section == "CC":
        f = head.split(":")
        default = None
        if len(f) == 2:
            m = _DEFAULT.match(f[1])
            if not m:
                raise ParseError("expected CC:DEFAULT=xx")
            default = _int_or_null(m.group(1), "DEFAULT")
        elif len(f) != 1:
            raise ParseError("expected CC_NUMBER NAME or CC_NUMBER:DEFAULT=xx NAME")
        return ControlChange(_int_or_null(f[0], "CC") or 0, name, default)
    if section == "CC_PAIR":
        f = head.split(":")
        default = None
        if len(f) == 3:
            m = _DEFAULT.match(f[2])
            if not m:
                raise ParseError("expected MSB:LSB:DEFAULT=xx")
            default = _int_or_null(m.group(1), "DEFAULT")
        elif len(f) != 2:
            raise ParseError("expected CC_MSB:CC_LSB NAME")
        return CCPair(_int_or_null(f[0], "MSB") or 0, _int_or_null(f[1], "LSB") or 0, name,
                      default)
    if section == "NRPN":
        f = head.split(":")
        default = None
        if len(f) == 4:
            m = _DEFAULT.match(f[3])
            if not m:
                raise ParseError("expected MSB:LSB:DEPTH:DEFAULT=xx")
            default = _int_or_null(m.group(1), "DEFAULT")
            f = f[:3]
        if len(f) != 3:
            raise ParseError("expected MSB:LSB:DEPTH NAME")
        msb = None if f[0] == "" else _int_or_null(f[0], "MSB")
        return Nrpn(lsb=_int_or_null(f[1], "LSB") or 0, depth=_int_or_null(f[2], "DEPTH") or 0,
                    name=name, msb=msb, default=default)
    if section == "ASSIGN":
        tokens = body.split()
        pot = _int_or_null(tokens[0], "POT_NUMBER") or 0
        if len(tokens) < 2 or tokens[1].upper() == "NULL":
            return Assign(pot, None)
        typ, _, value = tokens[1].partition(":")
        default = None
        for extra in tokens[2:]:
            m = _DEFAULT.match(extra)
            if m:
                default = m.group(1)
            elif typ.upper() not in ("PB", "AT"):
                warn(f"text after the assignment is not in the spec: {' '.join(tokens[2:])!r}")
                break
        return Assign(pot, typ.upper(), value or None, default)
    if section == "AUTOMATION":
        typ, _, value = head.partition(":")
        return Automation(typ.upper(), value or None)
    raise ParseError(f"unknown section {section}")


_ATTR = {"DRUMLANES": "drumlanes", "PC": "pc", "CC": "cc", "CC_PAIR": "cc_pair",
         "NRPN": "nrpn", "ASSIGN": "assign", "AUTOMATION": "automation"}


def parse(text: str) -> tuple[Definition, list[Issue]]:
    d = Definition()
    issues: list[Issue] = []
    where_line: dict[str, int] = {}
    section: str | None = None
    comment_lines: list[str] = []
    saw_version = False

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"\[(/?)([A-Z_]+)\]", line.upper())
        if m:
            closing, name = m.group(1) == "/", m.group(2)
            if name not in SECTIONS:
                issues.append(Issue("error", name, f"unknown section [{name}]", lineno))
                section = None if closing else "__unknown__"
            elif closing:
                if section != name:
                    issues.append(Issue("error", name, f"[/{name}] without [{name}]", lineno))
                section = None
            else:
                if section is not None:
                    issues.append(Issue("error", name, f"[{name}] opened inside [{section}]",
                                        lineno))
                section = name
            continue
        if section == "__unknown__":
            continue
        if section == "COMMENT":
            comment_lines.append(line)
            continue
        if section is not None:
            attr = _ATTR[section]
            try:
                entry = _entry(section, line, lambda msg, s=section, n=lineno: issues.append(
                    Issue("warning", s, msg, n)))
            except (ParseError, IndexError) as exc:
                issues.append(Issue("error", section, str(exc), lineno))
                continue
            getattr(d, attr).append(entry)
            where_line[f"{section}[{len(getattr(d, attr)) - 1}]"] = lineno
            continue
        key, value = _split_first(line)
        key = key.upper()
        if key not in _HEADER_KEYS:
            issues.append(Issue("error", key, f"unknown command {key}", lineno))
            continue
        where_line[key] = lineno
        try:
            if key == "VERSION":
                saw_version = True
                if value != "1":
                    issues.append(Issue("error", "VERSION", "VERSION must be 1", lineno))
            elif key == "TRACKNAME":
                d.trackname = _null(value)
            elif key in ("TYPE", "OUTPORT", "INPORT"):
                setattr(d, key.lower(), None if _null(value) is None else value.upper())
            elif key in ("OUTCHAN", "MAXRATE"):
                setattr(d, key.lower(), _int_or_null(value, key))
            elif key == "INCHAN":
                v = _null(value)
                d.inchan = None if v is None else ("ALL" if v.upper() == "ALL"
                                                   else _int_or_null(v, "INCHAN"))
        except ParseError as exc:
            issues.append(Issue("error", key, str(exc), lineno))

    if section is not None and section != "__unknown__":
        issues.append(Issue("error", section, f"[{section}] is never closed", None))
    if not saw_version:
        issues.append(Issue("warning", "VERSION", "no VERSION line (expected VERSION 1)", None))
    d.comment = "\n".join(comment_lines)
    for issue in d.validate():
        issues.append(replace(issue, line=where_line.get(issue.where)))
    return d, issues


def parse_strict(text: str) -> Definition:
    d, issues = parse(text)
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        raise ParseError("; ".join(f"{i.where}: {i.message}" for i in errors[:5]))
    return d
