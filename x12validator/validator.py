"""Run every check on an X12 file and return a report of the issues found."""

from __future__ import annotations

from . import claims, envelope, remittance, values
from .envelope import Transaction
from .parser import ParseError, parse
from .report import Report, loc
from .rules import ELEMENT_RULES, ElementRule


def _check_element(rule: ElementRule, seg, report: Report) -> None:
    raw = seg.get(rule.number)
    where = loc(seg, rule.number)
    if not raw:
        if rule.required:
            report.error("REQUIRED_ELEMENT", seg, where, f"{rule.name} is required")
        return
    if rule.kind == "amount" and values.amount(raw) is None:
        report.error("INVALID_AMOUNT", seg, where, f"{rule.name} {raw!r} is not a valid amount")
    elif rule.kind == "quantity":
        count = values.amount(raw)
        if count is None or count <= 0:
            report.error("INVALID_QUANTITY", seg, where, f"{rule.name} {raw!r} must be a number above zero")
    elif rule.kind == "date" and values.ccyymmdd(raw) is None:
        report.error("INVALID_DATE", seg, where, f"{rule.name} {raw!r} is not a real CCYYMMDD date")
    if rule.table is not None and raw not in rule.table:
        allowed = ", ".join(sorted(rule.table, key=lambda c: (len(c), c)))
        report.error("INVALID_CODE", seg, where, f"{rule.name} {raw!r} is not an allowed code ({allowed})")


def _check_elements(tx: Transaction, report: Report) -> None:
    rules = [r for r in ELEMENT_RULES if r.transaction in {"*", tx.label}]
    for seg in tx.body:
        for rule in rules:
            if rule.segment == seg.id:
                _check_element(rule, seg, report)


def _check_npis(tx: Transaction, report: Report) -> None:
    """Any provider identified as "XX" (NPI) must carry a valid 10-digit NPI."""
    for seg in tx.body:
        if seg.id == "NM1" and seg.get(8) == "XX":
            number = 9
        elif seg.id == "N1" and seg.get(3) == "XX":
            number = 4
        else:
            continue
        npi = seg.get(number)
        if not values.npi_ok(npi):
            report.error("INVALID_NPI", seg, loc(seg, number),
                         f"{npi!r} is not a valid NPI (10 digits with a correct check digit)")


def validate(text: str) -> Report:
    """Validate the text of an X12 837P or 835 file and return a :class:`Report`."""
    report = Report()
    try:
        segments = parse(text)
    except ParseError as exc:
        report.error("PARSE_ERROR", None, "file", str(exc))
        return report

    interchange = envelope.build(segments, report)
    envelope.check_interchange(interchange, report)

    for tx in interchange.transactions:
        if tx.label is None:
            continue                                    # UNSUPPORTED_TRANSACTION already reported
        report.transactions.append(tx.label)
        _check_elements(tx, report)
        _check_npis(tx, report)
        if tx.label == "837P":
            claims.check_dtp_dates(tx, report)
            claims.check(tx, report)
        else:
            remittance.check(tx, report)

    # Show issues in file order, so they read top to bottom like the file.
    report.issues.sort(key=lambda issue: issue.segment)
    return report
