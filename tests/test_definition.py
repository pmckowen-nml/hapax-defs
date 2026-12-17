"""Grammar rules from Squarp's template, one fixture per rule, plus round trips
over every vendored definition (155 endlesscoil files, plus Squarp's official
examples when fetched locally)."""
from pathlib import Path

import pytest

from hapax_defs.definition import Assign, Automation, Definition, DrumLane, Nrpn
from hapax_defs.parser import parse

DATA = Path(__file__).resolve().parents[1] / "data"

GOOD = """VERSION 1
TRACKNAME Prophet 6
TYPE POLYAT
OUTPORT USBD3
OUTCHAN 2
INPORT USBH16
INCHAN ALL
MAXRATE 24
[DRUMLANES]
1:NULL:2:36 KICK
2:100:G1:NULL NULL
16:NULL:CVG4:60 RIM
[/DRUMLANES]
[PC]
3 FAT LEAD
123:34:NULL HARMONICA
[/PC]
[CC]
12 FILTER RES
74:DEFAULT=64 CUTOFF
[/CC]
[CC_PAIR]
1:33:DEFAULT=8192 MOD WHEEL HR
[/CC_PAIR]
[NRPN]
0:1026:7 FOO
:2000:14:DEFAULT=9000 BAR
8:2:7 BAZ
[/NRPN]
[ASSIGN]
1 CC:74 DEFAULT=64
2 PB
3 CV:2 DEFAULT=-4.25V
4 NRPN:1:2:14 DEFAULT=16000
5 NULL
[/ASSIGN]
[AUTOMATION]
CC:74
PB
NRPN:8:2:7
CV:1
[/AUTOMATION]
[COMMENT]
Prophet 6 on USB port 3
[/COMMENT]
"""


def errors(text):
    return [i for i in parse(text)[1] if i.severity == "error"]


def test_full_spec_example_is_valid_and_round_trips():
    d, issues = parse(GOOD)
    assert [i for i in issues if i.severity == "error"] == []
    assert d.type == "POLYAT" and d.outport == "USBD3" and d.inchan == "ALL"
    assert d.drumlanes[1].chan == "G1" and d.drumlanes[1].name is None
    assert d.nrpn[1].msb is None and d.nrpn[1].lsb == 2000
    assert d.assign[2].default == "-4.25V" and d.assign[4].type is None
    again, issues2 = parse(d.emit())
    assert again == d and not [i for i in issues2 if i.severity == "error"]


@pytest.mark.parametrize("line_block,needle", [
    ("TYPE SYNTH", "TYPE"),
    ("OUTPORT USBD17", "OUTPORT"),
    ("OUTCHAN 17", "OUTCHAN"),
    ("INPORT C", "INPORT"),
    ("MAXRATE 5", "MAXRATE"),
    ("VERSION 2", "VERSION"),
    ("[DRUMLANES]\n17:NULL:1:36 X\n[/DRUMLANES]", "ROW must be 1-16"),
    ("[DRUMLANES]\n1:NULL:G5:36 X\n[/DRUMLANES]", "CHAN"),
    ("[DRUMLANES]\n1:NULL:1:36 A\n1:NULL:1:38 B\n[/DRUMLANES]", "twice"),
    ("[PC]\n129 X\n[/PC]", "PC must be 1-128"),
    ("[CC]\n74:DEFAULT=128 X\n[/CC]", "DEFAULT must be 0-127"),
    ("[CC_PAIR]\n1:33:DEFAULT=16384 X\n[/CC_PAIR]", "0-16383"),
    ("[NRPN]\n1:200:7 X\n[/NRPN]", "only MSB 0/omitted"),
    ("[NRPN]\n1:2:8 X\n[/NRPN]", "DEPTH must be 7 or 14"),
    ("[NRPN]\n1:2:7:DEFAULT=200 X\n[/NRPN]", "0-127 for a 7-bit"),
    ("[ASSIGN]\n9 CC:1\n[/ASSIGN]", "POT_NUMBER"),
    ("[ASSIGN]\n1 CC:120\n[/ASSIGN]", "0-119"),
    ("[ASSIGN]\n1 CV:5\n[/ASSIGN]", "CV must be 1-4"),
    ("[ASSIGN]\n1 CV:1 DEFAULT=6V\n[/ASSIGN]", "-5V..5V"),
    ("[ASSIGN]\n1 CC:1\n1 CC:2\n[/ASSIGN]", "assigned twice"),
    ("[AUTOMATION]\nXY:1\n[/AUTOMATION]", "TYPE must be"),
    ("[AUTOMATION]\n" + "\n".join(f"CC:{i}" for i in range(65)) + "\n[/AUTOMATION]", "64"),
    ("[CC]\n74 X", "never closed"),
    ("[BOGUS]\n[/BOGUS]", "unknown section"),
    ("FOO 1", "unknown command"),
])
def test_each_rule_fires(line_block, needle):
    errs = errors("VERSION 1\n" + line_block if not line_block.startswith("VERSION")
                  else line_block)
    assert any(needle in e.message or needle == e.where for e in errs), errs


def test_errors_carry_line_numbers():
    errs = errors("VERSION 1\n\n[CC]\n12 OK\n74:DEFAULT=300 BAD\n[/CC]\n")
    assert errs[0].line == 5


def test_out_of_spec_names_and_assign_trailers_are_warnings():
    _, issues = parse("VERSION 1\n[CC]\n74 Osc1 Den. Detune\n[/CC]\n"
                      "[ASSIGN]\n1 CC:16 CTL A\n[/ASSIGN]\n")
    assert [i.severity for i in issues] == ["warning", "warning"]


def test_warnings_not_errors():
    _, issues = parse("VERSION 1\nTYPE POLY\n[DRUMLANES]\n1:NULL:1:36 K\n[/DRUMLANES]\n")
    assert [i.severity for i in issues] == ["warning"]


def test_emit_writes_every_section_in_template_order():
    text = Definition(trackname="X").emit()
    order = [text.index(f"\n[{s}]\n") for s in
             ("DRUMLANES", "PC", "CC", "CC_PAIR", "NRPN", "ASSIGN", "AUTOMATION", "COMMENT")]
    assert order == sorted(order) and text.startswith("VERSION 1\n")


def test_pb_at_ignore_value_and_default():
    assert Assign(2, "PB", "99", "5").emit() == "2 PB"
    assert Automation("AT", "7").emit() == "AT"
    assert Nrpn(lsb=2000, depth=7, name="X").emit() == ":2000:7 X"
    assert DrumLane(1).emit() == "1:NULL:NULL:NULL NULL"


# -- vendored definitions -------------------------------------------------- #
SQUARP = sorted((DATA / "squarp").glob("*.txt"))
COMMUNITY = sorted((DATA / "endlesscoil").rglob("*.txt"))


# Squarp's official files are not redistributed; fetch them with
# `python scripts/update_data.py --squarp` to run this test locally.
@pytest.mark.skipif(not SQUARP, reason="run scripts/update_data.py --squarp to fetch")
@pytest.mark.parametrize("path", SQUARP or [None], ids=lambda p: p.name if p else "absent")
def test_squarp_official_files_are_valid(path):
    d, issues = parse(path.read_text(encoding="utf-8"))
    assert [i for i in issues if i.severity == "error"] == [], path.name
    assert parse(d.emit())[0] == d


def test_community_library_round_trips_semantically():
    assert len(COMMUNITY) >= 150
    for path in COMMUNITY:
        d, _ = parse(path.read_text(encoding="utf-8", errors="replace"))
        assert parse(d.emit())[0] == d, path


# Measured 2026-09-25 against endlesscoil fd4d9df: the invalid files use pre-spec
# syntax (MSB:LSB pairs inside [CC], NRPN defaults without DEFAULT=, PC 0), which
# the community reports as failing on current firmware. Ratchet: a parser change
# may make MORE files valid, never fewer. Legacy auto-upgrade is a planned feature.
COMMUNITY_VALID_BASELINE = 132  # of 155


def test_community_library_validity_ratchet():
    valid = sum(1 for p in COMMUNITY
                if not errors(p.read_text(encoding="utf-8", errors="replace")))
    print(f"community valid: {valid}/{len(COMMUNITY)}")
    assert valid >= COMMUNITY_VALID_BASELINE, f"{valid} < {COMMUNITY_VALID_BASELINE}"
