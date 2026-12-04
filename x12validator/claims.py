"""Checks for the 837P professional claim.

An 837P is organised as a tree of HL ("hierarchical level") segments::

    1000A  NM1*41  submitter (who built the file)
    1000B  NM1*40  receiver (the payer or clearinghouse)
    2000A  HL*1**20       billing provider
      2010AA NM1*85         its name, address and NPI
    2000B  HL*2*1*22      subscriber (the insured person), child of HL 1
      SBR                   which payer is primary, secondary...
      2010BA NM1*IL         subscriber name, member ID, DMG birth date
      2010BB NM1*PR         payer name
      2300   CLM            one claim: ID, total charge, place of service
             HI             diagnosis codes (ICD-10)
        2400 LX/SV1/DTP     service lines: procedure, charge, units, date

A patient who is not the subscriber (a child on a parent's plan) gets one more
level, ``HL*3*2*23`` with ``PAT`` and ``NM1*QC``, and the claim sits under it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from . import values
from .envelope import Transaction
from .parser import Segment, find
from .report import Report, loc
from .rules import (
    CLAIM_FREQUENCY, HL_LEVELS, HL_PARENT_LEVEL, OTHER_DIAGNOSIS, PRINCIPAL_DIAGNOSIS,
    PROCEDURE_QUALIFIERS,
)


# --- splitting the transaction into loops ---------------------------------------------
@dataclass
class ServiceLine:              # loop 2400
    lx: Segment
    segments: list[Segment] = field(default_factory=list)


@dataclass
class Claim:                    # loop 2300
    clm: Segment
    segments: list[Segment] = field(default_factory=list)   # CLM up to the first LX
    lines: list[ServiceLine] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.clm.get(1) or "?"


@dataclass
class Level:                    # loops 2000A / 2000B / 2000C
    hl: Segment
    segments: list[Segment] = field(default_factory=list)   # HL up to the first CLM
    claims: list[Claim] = field(default_factory=list)

    @property
    def code(self) -> str:
        return self.hl.get(3)


def split(tx: Transaction) -> tuple[list[Segment], list[Level]]:
    """Return the header segments (before the first HL) and the HL levels with their claims."""
    header: list[Segment] = []
    levels: list[Level] = []
    level = claim = line = None
    for seg in tx.body:
        if seg.id == "HL":
            level, claim, line = Level(seg, [seg]), None, None
            levels.append(level)
        elif level is None:
            header.append(seg)
        elif seg.id == "CLM":
            claim, line = Claim(seg, [seg]), None
            level.claims.append(claim)
        elif claim is None:
            level.segments.append(seg)
        elif seg.id == "LX":
            line = ServiceLine(seg, [seg])
            claim.lines.append(line)
        elif line is None:
            claim.segments.append(seg)
        else:
            line.segments.append(seg)
    return header, levels


# --- checks ---------------------------------------------------------------------------
def check(tx: Transaction, report: Report) -> None:
    header, levels = split(tx)
    _check_header(tx, header, report)
    _check_hierarchy(tx, levels, report)

    claims = [claim for level in levels for claim in level.claims]
    report.claims += len(claims)
    if levels and not claims:
        report.error("MISSING_LOOP", tx.st, "2300", "the 837 has no claims (CLM)")

    seen: set[str] = set()
    for level in levels:
        birth = _birth_date(level)
        for claim in level.claims:
            if claim.clm.get(1) in seen:
                report.warning("DUPLICATE_CLAIM_ID", claim.clm, "CLM01",
                               f"claim ID {claim.id!r} appears more than once in this transaction set")
            seen.add(claim.clm.get(1))
            _check_claim(tx, claim, birth, report)


def _check_header(tx: Transaction, header: list[Segment], report: Report) -> None:
    if find(header, "BHT") is None:
        report.error("MISSING_SEGMENT", tx.st, "BHT", "the 837 needs a BHT (beginning of hierarchical transaction)")
    if find(header, "NM1", "41") is None:
        report.error("MISSING_LOOP", tx.st, "1000A", "submitter name (NM1*41) is missing")
    if find(header, "NM1", "40") is None:
        report.error("MISSING_LOOP", tx.st, "1000B", "receiver name (NM1*40) is missing")


def _check_hierarchy(tx: Transaction, levels: list[Level], report: Report) -> None:
    """HL IDs count 1, 2, 3...; each HL02 points at an earlier HL of the right level."""
    by_id: dict[str, Level] = {}
    for expected, level in enumerate(levels, start=1):
        hl = level.hl
        if hl.get(1) != str(expected):
            report.error("HL_SEQUENCE", hl, "HL01", f"HL ID is {hl.get(1)!r}; expected {expected}")
        if level.code not in HL_LEVELS:
            report.error("INVALID_CODE", hl, "HL03",
                         f"level code {level.code!r} is not supported (use 20, 22 or 23)")
        else:
            parent_id, needed = hl.get(2), HL_PARENT_LEVEL[level.code]
            parent = by_id.get(parent_id)
            if needed == "" and parent_id:
                report.error("HL_PARENT", hl, "HL02", f"a {HL_LEVELS[level.code]} level has no parent")
            elif needed and (parent is None or parent.code != needed):
                report.error("HL_PARENT", hl, "HL02",
                             f"a {HL_LEVELS[level.code]} must point to an earlier "
                             f"{HL_LEVELS[needed]} HL, not {parent_id!r}")
        by_id[hl.get(1)] = level

    # HL04 says whether a level has children ("1") or not ("0").
    parents = {level.hl.get(2) for level in levels}
    for level in levels:
        has_children = level.hl.get(1) in parents
        flag = level.hl.get(4)
        if flag in {"0", "1"} and (flag == "1") != has_children:
            report.error("HL_CHILD_CODE", level.hl, "HL04",
                         f"HL04 is {flag} but this level {'has' if has_children else 'has no'} child levels")

    codes = [level.code for level in levels]
    if "20" not in codes:
        report.error("MISSING_LOOP", tx.st, "2000A", "billing provider level (HL*..*20) is missing")
    if "22" not in codes:
        report.error("MISSING_LOOP", tx.st, "2000B", "subscriber level (HL*..*22) is missing")

    for level in levels:
        segs = level.segments
        if level.code == "20":
            provider = find(segs, "NM1", "85")
            if provider is None:
                report.error("MISSING_LOOP", level.hl, "2010AA", "billing provider name (NM1*85) is missing")
            elif provider.get(8) != "XX":
                report.error("INVALID_CODE", provider, "NM108",
                             "the billing provider must be identified by NPI (NM108 = XX)")
        elif level.code == "22":
            if find(segs, "SBR") is None:
                report.error("MISSING_SEGMENT", level.hl, "SBR", "subscriber information (SBR) is missing")
            if find(segs, "NM1", "IL") is None:
                report.error("MISSING_LOOP", level.hl, "2010BA", "subscriber name (NM1*IL) is missing")
            if find(segs, "NM1", "PR") is None:
                report.error("MISSING_LOOP", level.hl, "2010BB", "payer name (NM1*PR) is missing")
        elif level.code == "23":
            if find(segs, "NM1", "QC") is None:
                report.error("MISSING_LOOP", level.hl, "2010CA", "patient name (NM1*QC) is missing")
        if level.claims and level.code == "20":
            report.error("UNEXPECTED_SEGMENT", level.claims[0].clm, "CLM",
                         "a claim must sit under a subscriber or patient level, not the billing provider")


def _birth_date(level: Level) -> date | None:
    """Birth date (DMG02) of the person this level's claims are for."""
    dmg = find(level.segments, "DMG")
    return values.ccyymmdd(dmg.get(2)) if dmg is not None else None


def service_dates(dtp: Segment) -> tuple[date, date] | None:
    """Read a DTP segment's date (D8) or date range (RD8). None if it is not valid."""
    if dtp.get(2) == "D8":
        day = values.ccyymmdd(dtp.get(3))
        return (day, day) if day else None
    if dtp.get(2) == "RD8":
        return values.date_range(dtp.get(3))
    return None


def check_dtp_dates(tx: Transaction, report: Report) -> None:
    """Every DTP date must be a real date in the format its DTP02 declares."""
    for dtp in tx.body:
        if dtp.id == "DTP" and dtp.get(2) in {"D8", "RD8"} and dtp.get(3) and service_dates(dtp) is None:
            report.error("INVALID_DATE", dtp, "DTP03",
                         f"{dtp.get(3)!r} is not a valid {dtp.get(2)} date (DTP*{dtp.get(1)})")


def _check_claim(tx: Transaction, claim: Claim, birth: date | None, report: Report) -> None:
    clm = claim.clm
    where = f"claim {claim.id}"

    # CLM05 is a composite: place of service : facility qualifier B : frequency code
    place, frequency = clm.component(5, 1), clm.component(5, 3)
    if clm.get(5):
        if not (len(place) == 2 and place.isdigit()):
            report.error("INVALID_CODE", clm, "CLM05-1", f"{where}: place of service {place!r} must be 2 digits")
        if frequency not in CLAIM_FREQUENCY:
            report.error("INVALID_CODE", clm, "CLM05-3",
                         f"{where}: frequency code {frequency!r} must be 1 (original), 7 (replacement) or 8 (void)")

    diagnoses = _check_diagnoses(claim, where, report)

    if not claim.lines:
        report.error("MISSING_LOOP", clm, "2400", f"{where} has no service lines (LX/SV1)")
        return

    claim_date = find(claim.segments, "DTP", "472")
    line_total = Decimal(0)
    totals_ok = True
    billed: dict[tuple, int] = {}       # (procedure, modifiers, dates) -> first line number
    for number, line in enumerate(claim.lines, start=1):
        sv1 = find(line.segments, "SV1")
        if sv1 is None:
            report.error("MISSING_SEGMENT", line.lx, "SV1", f"{where} line {number} has no SV1 service segment")
            totals_ok = False
            continue
        _check_procedure(sv1, f"{where} line {number}", report)
        if diagnoses:
            _check_pointers(sv1, len(diagnoses), f"{where} line {number}", report)
        charge = values.amount(sv1.get(2))
        if charge is None:
            totals_ok = False
        else:
            line_total += charge

        dtp = find(line.segments, "DTP", "472") or claim_date
        if dtp is None:
            report.error("MISSING_SEGMENT", line.lx, "DTP", f"{where} line {number} has no date of service (DTP*472)")
            continue
        dates = service_dates(dtp)
        if dates is None:
            continue                       # already reported by check_dtp_dates
        start, end = dates
        if tx.created and end > tx.created:
            report.error("FUTURE_DATE", dtp, "DTP03",
                         f"{where} line {number}: date of service {end:%Y-%m-%d} is after the file "
                         f"was created ({tx.created:%Y-%m-%d})")
        if birth and start < birth:
            report.error("BIRTH_AFTER_SERVICE", dtp, "DTP03",
                         f"{where} line {number}: date of service {start:%Y-%m-%d} is before the "
                         f"patient's birth date ({birth:%Y-%m-%d})")
        _check_duplicate_line(sv1, dates, number, billed, where, report)

    # The claim total must equal the sum of its line charges.
    total = values.amount(clm.get(2))
    if totals_ok and total is not None and total != line_total:
        report.error("CLAIM_TOTAL_MISMATCH", clm, "CLM02",
                     f"{where} total is {values.money(total)} but its service lines add up to "
                     f"{values.money(line_total)}")


def _check_diagnoses(claim: Claim, where: str, report: Report) -> list[str]:
    """Check the HI segment and return its diagnosis codes in order (pointer 1 = first code)."""
    his = [s for s in claim.segments if s.id == "HI"]
    if not his:
        report.error("MISSING_SEGMENT", claim.clm, "HI", f"{where} has no diagnosis codes (HI)")
        return []
    codes: list[str] = []
    for hi in his:
        for number in range(1, len(hi.elements)):
            if not hi.get(number):
                continue
            qualifier, code = hi.component(number, 1), hi.component(number, 2)
            expected = PRINCIPAL_DIAGNOSIS if not codes else OTHER_DIAGNOSIS
            if qualifier != expected:
                kind = "principal" if expected == PRINCIPAL_DIAGNOSIS else "other"
                report.error("INVALID_CODE", hi, loc(hi, number, 1),
                             f"{where}: {kind} diagnosis qualifier should be {expected}, not {qualifier!r}")
            if not values.icd10_ok(code):
                report.error("INVALID_DIAGNOSIS", hi, loc(hi, number, 2),
                             f"{where}: {code!r} is not a valid ICD-10-CM code (letter, digit, then 1-5 "
                             f"letters or digits, no decimal point)")
            codes.append(code)
    return codes


def _check_procedure(sv1: Segment, where: str, report: Report) -> None:
    qualifier, code = sv1.component(1, 1), sv1.component(1, 2)
    if not sv1.get(1):
        return                                  # reported by the element rules
    if qualifier not in PROCEDURE_QUALIFIERS:
        report.error("INVALID_CODE", sv1, "SV101-1",
                     f"{where}: procedure code qualifier {qualifier!r} should be HC (CPT/HCPCS)")
    if not (len(code) == 5 and code.isalnum()):
        report.error("INVALID_CODE", sv1, "SV101-2",
                     f"{where}: procedure code {code!r} must be 5 letters or digits (e.g. 99213)")


def _check_duplicate_line(sv1: Segment, dates: tuple[date, date], number: int,
                          billed: dict[tuple, int], where: str, report: Report) -> None:
    """Warn when a line bills the same procedure, with the same modifiers, on the same date
    as an earlier line of the same claim.

    Payers usually deny the second line as a duplicate. A real repeat (the same test run twice
    in a day, for example) is told apart with a modifier such as 76, 77 or 91, so different
    modifiers mean it is not a duplicate. Modifier order doesn't matter: ``99213:25:59`` and
    ``99213:59:25`` are the same.
    """
    parts = sv1.components(1)
    if len(parts) < 2 or not parts[1]:
        return                                  # no procedure code: reported elsewhere
    modifiers = tuple(sorted(m for m in parts[2:6] if m))
    key = (parts[0], parts[1], modifiers, dates)
    first = billed.setdefault(key, number)
    if first == number:
        return
    start, end = dates
    when = f"{start:%Y-%m-%d}" if start == end else f"{start:%Y-%m-%d} to {end:%Y-%m-%d}"
    mods = f"modifiers {', '.join(modifiers)}" if modifiers else "no modifiers"
    report.warning("DUPLICATE_SERVICE_LINE", sv1, "SV101",
                   f"{where} line {number} bills procedure {parts[1]} ({mods}) on {when}, "
                   f"the same as line {first}; payers usually deny this as a duplicate unless a "
                   f"modifier such as 76, 77 or 91 shows it was a real repeat")


def _check_pointers(sv1: Segment, count: int, where: str, report: Report) -> None:
    """SV107 points at the claim's diagnoses by position (1 = first HI code), up to 4 pointers."""
    pointers = sv1.components(7)
    if not pointers:
        report.error("DIAGNOSIS_POINTER", sv1, "SV107", f"{where} has no diagnosis pointer (SV107-1)")
        return
    for index, pointer in enumerate(pointers[:4], start=1):
        if pointer and not (pointer.isdigit() and 1 <= int(pointer) <= count):
            report.error("DIAGNOSIS_POINTER", sv1, f"SV107-{index}",
                         f"{where}: pointer {pointer!r} does not match a diagnosis "
                         f"(the claim has {count})")
