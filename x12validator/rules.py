"""Code tables and element rules for the transactions this tool checks.

Everything here is plain data, so it is easy to read and easy to extend. The
checks that use it live in ``envelope.py``, ``claims.py`` and ``remittance.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- which transactions are supported ------------------------------------------------
# (ST01 transaction set ID, ST03 implementation guide) -> short label used in reports
SUPPORTED = {
    ("837", "005010X222A1"): "837P",   # professional claim (doctor's office, clinic)
    ("835", "005010X221A1"): "835",    # remittance advice (what the payer paid and why)
}

# GS01 functional identifier code that must wrap each transaction set.
FUNCTIONAL_ID = {"837": "HC", "835": "HP"}

# ISA12 interchange version. 00501 is HIPAA 5010, the version US payers use today.
INTERCHANGE_VERSIONS = {"00501"}

# ISA15 usage indicator: production or test data.
USAGE_INDICATORS = {"P": "production", "T": "test"}

# --- 837P code tables -----------------------------------------------------------------
HL_LEVELS = {
    "20": "billing provider (loop 2000A)",
    "22": "subscriber (loop 2000B)",
    "23": "patient (loop 2000C)",
}
# Which level each HL level must hang under ("" means it is a top level).
HL_PARENT_LEVEL = {"20": "", "22": "20", "23": "22"}

CLAIM_FREQUENCY = {"1": "original", "7": "replacement", "8": "void"}       # CLM05-3
PROCEDURE_QUALIFIERS = {"HC", "ER", "IV", "WK"}                               # SV101-1 (HC = CPT/HCPCS)
SERVICE_UNITS = {"UN": "units", "MJ": "minutes"}                              # SV103
PAYER_RESPONSIBILITY = set("ABCDEFGHPSTU")                                    # SBR01 (P = primary)
GENDER = {"F", "M", "U"}                                                      # DMG03
DATE_FORMATS = {"D8": "CCYYMMDD", "RD8": "CCYYMMDD-CCYYMMDD"}                 # DTP02

# HI01-1 must say "principal diagnosis"; later HI elements say "other diagnosis".
PRINCIPAL_DIAGNOSIS = "ABK"     # ICD-10-CM principal diagnosis
OTHER_DIAGNOSIS = "ABF"         # ICD-10-CM other diagnosis

# --- 835 code tables ------------------------------------------------------------------
PAYMENT_HANDLING = set("CDHIPUX")                                    # BPR01 (I = remittance only, C = payment + remittance)
CREDIT_DEBIT = {"C", "D"}                                            # BPR03
PAYMENT_METHOD = {"ACH", "BOP", "CHK", "FWT", "NON"}                 # BPR04
CLAIM_STATUS = {                                                      # CLP02
    "1": "processed as primary",
    "2": "processed as secondary",
    "3": "processed as tertiary",
    "4": "denied",
    "19": "processed as primary, forwarded to another payer",
    "20": "processed as secondary, forwarded to another payer",
    "21": "processed as tertiary, forwarded to another payer",
    "22": "reversal of previous payment",
    "23": "not our claim, forwarded",
    "25": "predetermination pricing only",
}
ADJUSTMENT_GROUPS = {                                                 # CAS01
    "CO": "contractual obligation (provider writes it off)",
    "PR": "patient responsibility",
    "OA": "other adjustment",
    "PI": "payer initiated reduction",
}


# --- element rules ------------------------------------------------------------------------
@dataclass(frozen=True)
class ElementRule:
    transaction: str               # "837P", "835" or "*" for both
    segment: str
    number: int
    name: str
    required: bool = False
    kind: str = ""                 # "amount", "date", "quantity" or "" (any text)
    table: frozenset[str] | None = None


def _rule(tx: str, seg: str, num: int, name: str, required: bool = False,
          kind: str = "", table=None) -> ElementRule:
    return ElementRule(tx, seg, num, name, required, kind, frozenset(table) if table is not None else None)


ELEMENT_RULES: tuple[ElementRule, ...] = (
    # 837P: header and parties
    _rule("837P", "BHT", 4, "Transaction Set Creation Date", True, "date"),
    _rule("837P", "SBR", 1, "Payer Responsibility Sequence", True, table=PAYER_RESPONSIBILITY),
    _rule("837P", "DMG", 2, "Date of Birth", True, "date"),
    _rule("837P", "DMG", 3, "Gender", False, table=GENDER),
    # 837P: claim and service lines
    _rule("837P", "CLM", 1, "Patient Control Number (claim ID)", True),
    _rule("837P", "CLM", 2, "Total Claim Charge Amount", True, "amount"),
    _rule("837P", "CLM", 5, "Place of Service / Claim Frequency", True),
    _rule("837P", "SV1", 1, "Procedure Code", True),
    _rule("837P", "SV1", 2, "Line Charge Amount", True, "amount"),
    _rule("837P", "SV1", 3, "Unit of Measure", True, table=SERVICE_UNITS),
    _rule("837P", "SV1", 4, "Service Unit Count", True, "quantity"),
    _rule("837P", "DTP", 2, "Date Format", True, table=DATE_FORMATS),
    _rule("837P", "DTP", 3, "Date", True),
    # 835: payment header
    _rule("835", "BPR", 1, "Transaction Handling Code", True, table=PAYMENT_HANDLING),
    _rule("835", "BPR", 2, "Total Provider Payment", True, "amount"),
    _rule("835", "BPR", 3, "Credit/Debit Flag", True, table=CREDIT_DEBIT),
    _rule("835", "BPR", 4, "Payment Method", True, table=PAYMENT_METHOD),
    _rule("835", "BPR", 16, "Payment Effective Date", True, "date"),
    _rule("835", "TRN", 2, "Check or EFT Trace Number", True),
    # 835: claims, services and adjustments
    _rule("835", "CLP", 1, "Patient Control Number (claim ID)", True),
    _rule("835", "CLP", 2, "Claim Status", True, table=CLAIM_STATUS),
    _rule("835", "CLP", 3, "Total Claim Charge", True, "amount"),
    _rule("835", "CLP", 4, "Claim Payment Amount", True, "amount"),
    _rule("835", "CLP", 5, "Patient Responsibility Amount", False, "amount"),
    _rule("835", "SVC", 1, "Procedure Code", True),
    _rule("835", "SVC", 2, "Line Charge Amount", True, "amount"),
    _rule("835", "SVC", 3, "Line Payment Amount", True, "amount"),
    _rule("835", "CAS", 1, "Adjustment Group Code", True, table=ADJUSTMENT_GROUPS),
    _rule("835", "DTM", 2, "Date", True, "date"),
    # both: names
    _rule("*", "NM1", 1, "Entity Identifier Code", True),
    _rule("*", "NM1", 2, "Entity Type Qualifier", True, table={"1", "2"}),
)
