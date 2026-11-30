"""The parser reads separators from the ISA, splits segments and handles messy input."""

import pytest

from x12validator import ParseError, parse
from x12validator.parser import find, find_delimiters
from tests.helpers import CLAIM_837, x12


def test_default_separators_are_read_from_the_isa():
    d = find_delimiters(x12(CLAIM_837))
    assert (d.element, d.component, d.repetition, d.segment) == ("*", ":", "^", "~")


def test_segments_and_positions():
    segments = parse(x12(CLAIM_837))
    assert [s.id for s in segments[:3]] == ["ISA", "GS", "ST"]
    assert segments[0].position == 1
    assert segments[-1].id == "IEA"
    assert len(segments) == len(CLAIM_837)


def test_element_numbering_follows_x12():
    clm = find(parse(x12(CLAIM_837)), "CLM")
    assert clm.get(1) == "PT1001"        # CLM01
    assert clm.get(2) == "150"           # CLM02
    assert clm.get(99) == ""             # missing elements read as empty


def test_composite_components():
    clm = find(parse(x12(CLAIM_837)), "CLM")
    assert clm.component(5, 1) == "11"   # CLM05-1 place of service
    assert clm.component(5, 3) == "1"    # CLM05-3 frequency code
    assert clm.component(5, 9) == ""
    assert clm.components(5) == ["11", "B", "1"]
    assert clm.components(3) == []


def test_find_by_qualifier():
    segments = parse(x12(CLAIM_837))
    assert find(segments, "NM1", "85").get(3) == "MAPLE STREET CLINIC"
    assert find(segments, "NM1", "ZZ") is None


@pytest.mark.parametrize("terminator", ["~", "~\n", "~\r\n"], ids=["one-line", "LF", "CRLF"])
def test_line_breaks_after_segments_are_ignored(terminator):
    segments = parse(x12(CLAIM_837, terminator=terminator))
    assert len(segments) == len(CLAIM_837)
    assert segments[3].id == "BHT"


def test_custom_separators():
    # Same file, but with | between elements, > between components and a line break ending segments.
    text = x12(CLAIM_837).replace("*", "|").replace(":", ">").replace("~\n", "\n")
    text = text.replace("|^|", "|!|", 1)   # ISA11 repetition separator
    segments = parse(text)
    d = segments[0].delimiters
    assert (d.element, d.component, d.repetition, d.segment) == ("|", ">", "!", "\n")
    assert find(segments, "CLM").component(5, 1) == "11"


def test_byte_order_mark_and_leading_blank_lines():
    assert parse("﻿\r\n" + x12(CLAIM_837))[0].id == "ISA"


def test_segment_str_rebuilds_the_text():
    assert str(parse(x12(CLAIM_837))[2]) == "ST*837*0001*005010X222A1"


@pytest.mark.parametrize("text, message", [
    ("", "empty"),
    ("   \n", "empty"),
    ("GS*HC*A*B*20260115*1200*1*X*005010X222A1~", "must start with an ISA"),
    ("ISA*00*short~", "too short"),
])
def test_unreadable_input(text, message):
    with pytest.raises(ParseError, match=message):
        parse(text)


def test_isa_with_too_few_elements():
    with pytest.raises(ParseError, match="16 elements"):
        parse("ISA*" + "X" * 120 + "~")


def test_separators_must_differ():
    text = x12(CLAIM_837).replace("*T*:~", "*T*~~", 1)       # component separator = segment terminator
    with pytest.raises(ParseError, match="separators"):
        parse(text)


def test_alphanumeric_separator_is_rejected():
    text = x12(CLAIM_837).replace("*T*:~", "*T*A~", 1)
    with pytest.raises(ParseError, match="separators"):
        parse(text)


@pytest.mark.parametrize("bad", ["clm", "1LX", "TOOLONG", "C"])
def test_invalid_segment_id(bad):
    text = x12(CLAIM_837).replace("CLM*", bad + "*", 1)
    with pytest.raises(ParseError, match="not a valid segment ID"):
        parse(text)


def test_older_isa11_is_not_a_repetition_separator():
    # Before version 00402, ISA11 was a standards ID ("U"), not a separator.
    text = x12(CLAIM_837).replace("*^*00501*", "*U*00401*", 1)
    assert parse(text)[0].delimiters.repetition == ""
