"""The X12 envelope: ISA/IEA around GS/GE groups around ST/SE transaction sets.

Think of it as three nested envelopes::

    ISA  interchange header   (who is sending to whom; control number ISA13)
      GS   functional group   (one kind of transaction; control number GS06)
        ST   transaction set  (one 837 or 835; control number ST02)
        ...  the actual claims or payments
        SE   transaction trailer: segment count + ST02 again
      GE   group trailer: number of ST/SE sets + GS06 again
    IEA  interchange trailer: number of GS/GE groups + ISA13 again

Each trailer repeats its header's control number and counts what it closes,
so a receiver can tell when a file was cut short or two files got mixed up.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import values
from .parser import ISA_WIDTHS, Segment
from .report import Report, loc
from .rules import FUNCTIONAL_ID, INTERCHANGE_VERSIONS, SUPPORTED, USAGE_INDICATORS


@dataclass
class Transaction:
    st: Segment
    gs: Segment
    segments: list[Segment] = field(default_factory=list)   # ST ... SE, both included
    se: Segment | None = None

    @property
    def label(self) -> str | None:
        """``837P`` or ``835`` when the transaction is supported, otherwise None."""
        return SUPPORTED.get((self.st.get(1), self.st.get(3) or self.gs.get(8)))

    @property
    def body(self) -> list[Segment]:
        """The segments between ST and SE."""
        end = -1 if self.se is not None else len(self.segments)
        return self.segments[1:end]

    @property
    def created(self) -> date | None:
        """The date the group was created (GS04), used to spot service dates in the future."""
        return values.ccyymmdd(self.gs.get(4))


@dataclass
class Group:
    gs: Segment
    transactions: list[Transaction] = field(default_factory=list)
    ge: Segment | None = None


@dataclass
class Interchange:
    isa: Segment
    groups: list[Group] = field(default_factory=list)
    iea: Segment | None = None

    @property
    def transactions(self) -> list[Transaction]:
        return [tx for group in self.groups for tx in group.transactions]


# --- building the envelope -------------------------------------------------------------
def build(segments: list[Segment], report: Report) -> Interchange:
    """Sort the segments into their envelopes, reporting anything missing or out of place."""
    inter = Interchange(segments[0])          # the parser guarantees the file starts with ISA
    group: Group | None = None
    tx: Transaction | None = None

    for seg in segments[1:]:
        if inter.iea is not None:
            report.error("UNEXPECTED_SEGMENT", seg, seg.id, f"{seg.id} appears after the IEA trailer")
            continue

        # Inside a transaction set, everything belongs to it until SE.
        if tx is not None:
            if seg.id == "SE":
                tx.segments.append(seg)
                tx.se = seg
                tx = None
                continue
            if seg.id not in {"ST", "GE", "GS", "IEA", "ISA"}:
                tx.segments.append(seg)
                continue
            _missing_trailer(report, tx.st, "SE", f"transaction set {tx.st.get(2)!r}")
            tx = None                          # ...and handle this segment below

        if seg.id == "GS":
            if group is not None:
                _missing_trailer(report, group.gs, "GE", f"group {group.gs.get(6)!r}")
            group = Group(seg)
            inter.groups.append(group)
        elif seg.id == "ST":
            if group is None:
                report.error("UNEXPECTED_SEGMENT", seg, "ST", "ST appears outside of a GS/GE group")
                tx = Transaction(seg, seg)     # read it so its segments are skipped, but don't check it
            else:
                tx = Transaction(seg, group.gs, [seg])
                group.transactions.append(tx)
        elif seg.id == "GE":
            if group is None:
                report.error("UNEXPECTED_SEGMENT", seg, "GE", "GE appears without a matching GS")
            else:
                group.ge = seg
                group = None
        elif seg.id == "IEA":
            if group is not None:
                _missing_trailer(report, group.gs, "GE", f"group {group.gs.get(6)!r}")
                group = None
            inter.iea = seg
        elif seg.id == "ISA":
            report.error("UNEXPECTED_SEGMENT", seg, "ISA", "only one interchange (ISA/IEA) per file is supported")
        else:
            report.error("UNEXPECTED_SEGMENT", seg, seg.id,
                         f"{seg.id} is outside of an ST/SE transaction set")

    # The file ended. Anything still open was never closed.
    if tx is not None:
        _missing_trailer(report, tx.st, "SE", f"transaction set {tx.st.get(2)!r}")
    if group is not None:
        _missing_trailer(report, group.gs, "GE", f"group {group.gs.get(6)!r}")
    if inter.iea is None:
        _missing_trailer(report, inter.isa, "IEA", "the interchange")
    return inter


def _missing_trailer(report: Report, header: Segment, trailer: str, what: str) -> None:
    report.error("MISSING_TRAILER", header, trailer, f"{what} has no {trailer} trailer")


# --- checking the envelope -------------------------------------------------------------
def _same_number(a: str, b: str) -> bool:
    """Control numbers match. ``101`` and ``0101`` are treated as the same number."""
    if a.isdigit() and b.isdigit():
        return int(a) == int(b)
    return a == b


def _check_count(report: Report, seg: Segment, number: int, actual: int, code: str, what: str) -> None:
    declared = seg.get(number)
    if not declared.isdigit():
        report.error(code, seg, loc(seg, number), f"{what} count {declared!r} is not a number")
    elif int(declared) != actual:
        report.error(code, seg, loc(seg, number), f"says {declared} {what} but there are {actual}")


def check_interchange(inter: Interchange, report: Report) -> None:
    isa = inter.isa

    # ISA is fixed width, so every element must be exactly the right length.
    for number, width in enumerate(ISA_WIDTHS, start=1):
        value = isa.get(number)
        if len(value) != width:
            report.error("ISA_FORMAT", isa, loc(isa, number),
                         f"ISA{number:02d} must be exactly {width} characters (it is {len(value)})")
    if not isa.get(13).isdigit():
        report.error("ISA_FORMAT", isa, "ISA13", f"interchange control number {isa.get(13)!r} must be 9 digits")

    if values.yymmdd(isa.get(9)) is None:
        report.error("INVALID_DATE", isa, "ISA09", f"interchange date {isa.get(9)!r} is not a real YYMMDD date")
    if not values.time_ok(isa.get(10)):
        report.error("INVALID_TIME", isa, "ISA10", f"interchange time {isa.get(10)!r} is not a real HHMM time")
    if isa.get(12) not in INTERCHANGE_VERSIONS:
        report.warning("UNKNOWN_VERSION", isa, "ISA12",
                       f"interchange version {isa.get(12)!r} is not 00501 (HIPAA 5010)")
    if isa.get(15) not in USAGE_INDICATORS:
        report.error("INVALID_CODE", isa, "ISA15", f"usage indicator {isa.get(15)!r} must be P or T")

    if inter.iea is not None:
        iea = inter.iea
        if not _same_number(iea.get(2), isa.get(13)):
            report.error("CONTROL_NUMBER_MISMATCH", iea, "IEA02",
                         f"IEA02 {iea.get(2)!r} does not match ISA13 {isa.get(13)!r}")
        _check_count(report, iea, 1, len(inter.groups), "GROUP_COUNT", "functional groups")

    for group in inter.groups:
        check_group(group, report)


def check_group(group: Group, report: Report) -> None:
    gs = group.gs
    for number, name in ((1, "Functional Identifier Code"), (6, "Group Control Number"), (8, "Version Code")):
        if not gs.get(number):
            report.error("REQUIRED_ELEMENT", gs, loc(gs, number), f"{name} is required")
    if values.ccyymmdd(gs.get(4)) is None:
        report.error("INVALID_DATE", gs, "GS04", f"group date {gs.get(4)!r} is not a real CCYYMMDD date")
    if not values.time_ok(gs.get(5)):
        report.error("INVALID_TIME", gs, "GS05", f"group time {gs.get(5)!r} is not a real time")

    if group.ge is not None:
        ge = group.ge
        if not _same_number(ge.get(2), gs.get(6)):
            report.error("CONTROL_NUMBER_MISMATCH", ge, "GE02",
                         f"GE02 {ge.get(2)!r} does not match GS06 {gs.get(6)!r}")
        _check_count(report, ge, 1, len(group.transactions), "TRANSACTION_COUNT", "transaction sets")

    seen: set[str] = set()
    for tx in group.transactions:
        number = tx.st.get(2)
        if number and number in seen:
            report.error("DUPLICATE_CONTROL_NUMBER", tx.st, "ST02",
                         f"transaction set control number {number!r} is used twice in this group")
        seen.add(number)
        check_transaction(tx, report)


def check_transaction(tx: Transaction, report: Report) -> None:
    st, gs = tx.st, tx.gs
    tx_id, guide = st.get(1), st.get(3)
    for number, name in ((1, "Transaction Set ID"), (2, "Transaction Set Control Number"),
                         (3, "Implementation Guide Version")):
        if not st.get(number):
            report.error("REQUIRED_ELEMENT", st, loc(st, number), f"{name} is required")

    if tx_id and guide and (tx_id, guide) not in SUPPORTED:
        supported = ", ".join(f"{t} {g}" for t, g in SUPPORTED)
        report.error("UNSUPPORTED_TRANSACTION", st, "ST01",
                     f"{tx_id} {guide} is not supported (supported: {supported})")
    if guide and gs.get(8) and guide != gs.get(8):
        report.error("VERSION_MISMATCH", st, "ST03", f"ST03 {guide!r} does not match GS08 {gs.get(8)!r}")
    expected_gs01 = FUNCTIONAL_ID.get(tx_id)
    if expected_gs01 and gs.get(1) and gs.get(1) != expected_gs01:
        report.error("FUNCTIONAL_ID_MISMATCH", gs, "GS01",
                     f"an {tx_id} must be in a GS01 = {expected_gs01} group, not {gs.get(1)!r}")

    if tx.se is not None:
        se = tx.se
        if not _same_number(se.get(2), st.get(2)):
            report.error("CONTROL_NUMBER_MISMATCH", se, "SE02",
                         f"SE02 {se.get(2)!r} does not match ST02 {st.get(2)!r}")
        # SE01 counts every segment from ST to SE, including both of them.
        _check_count(report, se, 1, len(tx.segments), "SEGMENT_COUNT", "segments")
