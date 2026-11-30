"""Checks for the 835 remittance advice (the payer's explanation of a payment).

An 835 says how much the payer sent and, claim by claim, why it paid what it did::

    BPR    total payment, payment method and date
    TRN    check or EFT trace number
    1000A  N1*PR   payer
    1000B  N1*PE   payee (the provider being paid), usually with its NPI
    2000   LX      a header number that groups claims
      2100 CLP     one claim: ID, status, charge, paid, patient responsibility
           CAS     claim-level adjustments
        2110 SVC   one service line: procedure, charge, paid
             CAS   line-level adjustments (contractual write-off, copay...)
    PLB    provider-level adjustments not tied to one claim (e.g. a refund taken back)

Every dollar has to be explained, so an 835 "balances" at three levels:

* service: SVC02 charge - SVC03 paid = the line's CAS adjustments
* claim:   CLP03 charge - CLP04 paid = the claim's CAS + all its lines' CAS
* payment: BPR02 total = the sum of CLP04 - the sum of PLB adjustments
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from . import values
from .envelope import Transaction
from .parser import Segment, find
from .report import Report, loc

# CAS repeats (reason code, amount, quantity) up to six times: CAS02-04, CAS05-07, ... CAS17-19.
CAS_AMOUNTS = (3, 6, 9, 12, 15, 18)
# PLB repeats (reason:reference, amount) up to six times: PLB03-04 ... PLB13-14.
PLB_AMOUNTS = (4, 6, 8, 10, 12, 14)


@dataclass
class ServicePayment:           # loop 2110
    svc: Segment
    segments: list[Segment] = field(default_factory=list)


@dataclass
class ClaimPayment:             # loop 2100
    clp: Segment
    segments: list[Segment] = field(default_factory=list)   # CLP up to the first SVC
    services: list[ServicePayment] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.clp.get(1) or "?"


def split(tx: Transaction) -> tuple[list[Segment], list[ClaimPayment], list[Segment]]:
    """Return the header segments, the claims (with their service lines) and the PLB segments."""
    header: list[Segment] = []
    claims: list[ClaimPayment] = []
    plbs: list[Segment] = []
    claim = service = None
    for seg in tx.body:
        if seg.id == "CLP":
            claim, service = ClaimPayment(seg, [seg]), None
            claims.append(claim)
        elif seg.id in {"LX", "PLB"}:
            claim = service = None             # LX starts a new group of claims; PLB ends them
            (plbs if seg.id == "PLB" else header).append(seg)
        elif claim is None:
            header.append(seg)
        elif seg.id == "SVC":
            service = ServicePayment(seg, [seg])
            claim.services.append(service)
        elif service is None:
            claim.segments.append(seg)
        else:
            service.segments.append(seg)
    return header, claims, plbs


def _adjustments(segments: list[Segment], report: Report, group: str | None = None) -> Decimal | None:
    """Add up the CAS amounts in these segments (only one group, e.g. "PR", if given).

    Returns None if any amount is unreadable, so a balance check is skipped
    instead of reporting a confusing second error.
    """
    total = Decimal(0)
    ok = True
    for cas in (s for s in segments if s.id == "CAS"):
        if group is not None and cas.get(1) != group:
            continue
        for number in CAS_AMOUNTS:
            if not cas.get(number):
                continue
            value = values.amount(cas.get(number))
            if value is None:
                ok = False
                if group is None:               # report each bad amount only once
                    report.error("INVALID_AMOUNT", cas, loc(cas, number),
                                 f"adjustment amount {cas.get(number)!r} is not a valid amount")
            else:
                total += value
    return total if ok else None


def check(tx: Transaction, report: Report) -> None:
    header, claims, plbs = split(tx)
    report.claims += len(claims)

    bpr = find(header, "BPR")
    if bpr is None:
        report.error("MISSING_SEGMENT", tx.st, "BPR", "the 835 needs a BPR (payment information)")
    if find(header, "TRN") is None:
        report.error("MISSING_SEGMENT", tx.st, "TRN", "the 835 needs a TRN (check or EFT trace number)")
    if find(header, "N1", "PR") is None:
        report.error("MISSING_LOOP", tx.st, "1000A", "payer identification (N1*PR) is missing")
    if find(header, "N1", "PE") is None:
        report.error("MISSING_LOOP", tx.st, "1000B", "payee identification (N1*PE) is missing")

    paid_total = Decimal(0)
    paid_ok = True
    for claim in claims:
        paid = _check_claim(claim, report)
        if paid is None:
            paid_ok = False
        else:
            paid_total += paid

    plb_total = Decimal(0)
    for plb in plbs:
        for number in PLB_AMOUNTS:
            if not plb.get(number):
                continue
            value = values.amount(plb.get(number))
            if value is None:
                paid_ok = False
                report.error("INVALID_AMOUNT", plb, loc(plb, number),
                             f"provider adjustment {plb.get(number)!r} is not a valid amount")
            else:
                plb_total += value

    # Payment level: what the payer sent must equal what the claims paid, minus PLB adjustments.
    payment = values.amount(bpr.get(2)) if bpr is not None else None
    if payment is not None and paid_ok and payment != paid_total - plb_total:
        expected = f"the claims paid {values.money(paid_total)}"
        if plbs:
            expected += (f" minus {values.money(plb_total)} in provider adjustments (PLB), "
                         f"which is {values.money(paid_total - plb_total)}")
        report.error("PAYMENT_TOTAL_MISMATCH", bpr, "BPR02",
                     f"total payment is {values.money(payment)} but {expected}")


def _check_claim(claim: ClaimPayment, report: Report) -> Decimal | None:
    """Check one claim and return its paid amount (CLP04), or None if unreadable."""
    clp = claim.clp
    where = f"claim {claim.id}"
    charge, paid = values.amount(clp.get(3)), values.amount(clp.get(4))

    # Service level: each line explains its own difference.
    line_adjust = Decimal(0)
    line_paid = Decimal(0)
    lines_ok = True
    for number, service in enumerate(claim.services, start=1):
        svc = service.svc
        s_charge, s_paid = values.amount(svc.get(2)), values.amount(svc.get(3))
        s_adjust = _adjustments(service.segments, report)
        if None in (s_charge, s_paid, s_adjust):
            lines_ok = False
            continue
        line_adjust += s_adjust
        line_paid += s_paid
        if s_charge - s_paid != s_adjust:
            report.error("SERVICE_BALANCE", svc, "SVC02",
                         f"{where} line {number}: charge {values.money(s_charge)} - paid {values.money(s_paid)} "
                         f"= {values.money(s_charge - s_paid)}, but its adjustments (CAS) add up to "
                         f"{values.money(s_adjust)}")

    claim_adjust = _adjustments(claim.segments, report)
    if None in (charge, paid, claim_adjust) or not lines_ok:
        return paid

    # Claim level: charge - paid must be explained by claim and line adjustments together.
    adjust = claim_adjust + line_adjust
    if charge - paid != adjust:
        report.error("CLAIM_BALANCE", clp, "CLP03",
                     f"{where}: charge {values.money(charge)} - paid {values.money(paid)} = "
                     f"{values.money(charge - paid)}, but its adjustments (CAS) add up to {values.money(adjust)}")

    if claim.services and paid != line_paid:
        report.error("CLAIM_PAID_MISMATCH", clp, "CLP04",
                     f"{where}: claim paid {values.money(paid)} but its service lines paid {values.money(line_paid)}")

    # CLP05 should match the patient responsibility (group PR) adjustments, e.g. copay and deductible.
    responsibility = values.amount(clp.get(5)) if clp.get(5) else None
    if responsibility is not None:
        pr_total = (_adjustments(claim.segments, report, "PR") or Decimal(0)) + sum(
            (_adjustments(s.segments, report, "PR") or Decimal(0) for s in claim.services), Decimal(0))
        if responsibility != pr_total:
            report.warning("PATIENT_RESP_MISMATCH", clp, "CLP05",
                           f"{where}: patient responsibility is {values.money(responsibility)} but the PR "
                           f"adjustments add up to {values.money(pr_total)}")
    return paid
