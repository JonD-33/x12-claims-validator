"""A small, dependency-free X12 parser.

An X12 file is plain text made of *segments*. Each segment starts with a 2 or 3
letter ID and ends with a segment terminator (usually ``~``). Inside a segment,
*elements* are split by an element separator (usually ``*``), and some elements
are *composites* whose parts are split by a component separator (usually ``:``)::

    ISA*00*          *00*          *ZZ*SUBMITTER01    *ZZ*PAYER01        *260115*1200*^*00501*000000101*0*T*:~
    GS*HC*SUBMITTER01*PAYER01*20260115*1200*101*X*005010X222A1~
    ST*837*0001*005010X222A1~
    CLM*PT1001*150***11:B:1*Y*A*Y*Y~
    ...

The separators are not fixed. Every file declares its own in the ISA segment:

* the 4th character of the file is the element separator,
* ISA11 is the repetition separator,
* ISA16 is the component separator,
* the character right after ISA16 is the segment terminator.

Element numbers follow the X12 convention, so ``CLM02`` is the second element
after the segment ID, and ``CLM05-3`` is the third component of ``CLM05``.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class ParseError(ValueError):
    """The text cannot be read as an X12 file at all."""


@dataclass(frozen=True)
class Delimiters:
    element: str = "*"
    component: str = ":"
    repetition: str = "^"
    segment: str = "~"


@dataclass
class Segment:
    id: str
    elements: list[str]        # elements[0] is the segment ID; elements[n] is <ID>0n
    position: int              # 1-based position of the segment in the file (ISA = 1)
    delimiters: Delimiters = field(default_factory=Delimiters)

    def get(self, number: int) -> str:
        """Raw value of element ``number`` (``""`` when absent)."""
        return self.elements[number] if number < len(self.elements) else ""

    def component(self, number: int, comp: int) -> str:
        """Component ``comp`` (1-based) of composite element ``number``."""
        parts = self.get(number).split(self.delimiters.component)
        return parts[comp - 1] if comp - 1 < len(parts) else ""

    def components(self, number: int) -> list[str]:
        value = self.get(number)
        return value.split(self.delimiters.component) if value else []

    def __str__(self) -> str:
        return self.delimiters.element.join(self.elements)


# The ISA segment is fixed width: every element always has exactly this many
# characters, padded with spaces. ISA01 is 2 characters, ISA02 is 10, and so on.
ISA_WIDTHS = (2, 10, 2, 10, 2, 15, 2, 15, 6, 4, 1, 5, 9, 1, 1, 1)


def find_delimiters(text: str) -> Delimiters:
    """Read the separators that the ISA segment declares."""
    if not text.startswith("ISA"):
        raise ParseError("an X12 file must start with an ISA segment")
    if len(text) < 106:
        raise ParseError("the file is too short to hold an ISA segment (106 characters)")

    element = text[3]
    # Split on the element separator instead of counting characters, so a
    # badly padded ISA can still be read and then reported precisely.
    parts = text.split(element, 16)
    if len(parts) < 17 or len(parts[16]) < 2:
        raise ParseError("the ISA segment does not have 16 elements")
    component = parts[16][0]           # ISA16
    segment = parts[16][1]             # the character right after ISA16
    repetition = parts[11][:1]         # ISA11

    chosen = [element, component, segment]
    if repetition and not repetition.isalnum() and repetition != " ":
        chosen.append(repetition)
    else:
        repetition = ""               # older versions used ISA11 for something else
    if any(c.isalnum() for c in chosen) or len(set(chosen)) != len(chosen):
        raise ParseError(f"the ISA declares invalid or repeated separators: {chosen!r}")
    return Delimiters(element, component, repetition, segment)


def parse(text: str) -> list[Segment]:
    """Split X12 text into a list of :class:`Segment`. Raises :class:`ParseError` if unreadable."""
    if not text or not text.strip():
        raise ParseError("file is empty")
    text = text.lstrip("﻿ \t\r\n")   # tolerate a byte-order mark or blank lines from Windows editors
    delimiters = find_delimiters(text)

    segments: list[Segment] = []
    for raw in text.split(delimiters.segment):
        # Many files put a line break after each "~" to make them readable.
        # Those line breaks are not part of the data, so strip them.
        raw = raw.strip("\r\n")
        if not raw.strip():
            continue
        elements = raw.split(delimiters.element)
        seg_id = elements[0]
        position = len(segments) + 1
        if not (2 <= len(seg_id) <= 3 and seg_id[0].isalpha() and seg_id.isalnum() and seg_id == seg_id.upper()):
            raise ParseError(f"segment {position}: {seg_id!r} is not a valid segment ID")
        segments.append(Segment(seg_id, elements, position, delimiters))
    return segments


def find(segments: list[Segment], seg_id: str, qualifier: str | None = None) -> Segment | None:
    """First segment with this ID (and, if given, with this value in element 01).

    ``find(segments, "NM1", "85")`` finds the billing provider's NM1*85.
    """
    for seg in segments:
        if seg.id == seg_id and (qualifier is None or seg.get(1) == qualifier):
            return seg
    return None
