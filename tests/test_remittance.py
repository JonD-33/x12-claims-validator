"""835 rules: required parts, balancing at service, claim and payment level, and code tables."""

import pytest

from x12validator import validate
from tests.helpers import REMIT_835, insert_after, set_element, without, x12


def codes(segments):
    return validate(x12(segments)).codes()


def only(segments):
    report = validate(x12(segments))
    assert len(report.issues) == 1, [str(i) for i in report.issues]
    return report.issues[0]


def test_clean_remittance():
    report = validate(x12(REMIT_835))
    assert report.is_valid and report.claims == 1 and report.transactions == ["835"]


@pytest.mark.parametrize("prefix, code, location", [
    ("TRN*", "MISSING_SEGMENT", "TRN"),
    ("N1*PR*", "MISSING_LOOP", "1000A"),
    ("N1*PE*", "MISSING_LOOP", "1000B"),
])
def test_required_parts(prefix, code, location):
    issue = only(without(REMIT_835, prefix))
    assert (issue.code, issue.location) == (code, location)


def test_missing_bpr():
    assert codes(without(REMIT_835, "BPR*")) == {"MISSING_SEGMENT"}


# --- balancing ----------------------------------------------------------------------------
def test_payment_total_must_match_claims():
    issue = only(set_element(REMIT_835, "BPR", 2, "120"))
    assert (issue.code, issue.location) == ("PAYMENT_TOTAL_MISMATCH", "BPR02")


def test_provider_adjustment_reduces_payment():
    segments = insert_after(REMIT_835, "CAS*CO*45*10", "PLB*1234567893*20261231*WO:REFUND0001*25")
    assert codes(segments) == {"PAYMENT_TOTAL_MISMATCH"}             # BPR02 still says 110
    assert codes(set_element(segments, "BPR", 2, "85")) == set()     # 110 - 25


def test_several_provider_adjustments_in_one_plb():
    plb = "PLB*1234567893*20261231*WO:REFUND0001*25*L6:INTEREST01*-5"
    segments = set_element(insert_after(REMIT_835, "CAS*CO*45*10", plb), "BPR", 2, "90")
    assert codes(segments) == set()


def test_unreadable_plb_amount():
    segments = insert_after(REMIT_835, "CAS*CO*45*10", "PLB*1234567893*20261231*WO:REFUND0001*X")
    assert codes(segments) == {"INVALID_AMOUNT"}


def test_claim_charge_minus_paid_must_equal_adjustments():
    issue = only(set_element(REMIT_835, "CLP", 3, "160"))
    assert (issue.code, issue.location) == ("CLAIM_BALANCE", "CLP03")


def test_claim_level_adjustments_count_toward_balance():
    segments = set_element(REMIT_835, "CLP", 3, "160")
    segments = insert_after(segments, "CLP*", "CAS*OA*23*10")
    assert codes(segments) == set()


def test_service_charge_minus_paid_must_equal_adjustments():
    issue = only(set_element(REMIT_835, "SVC", 2, "55", occurrence=2))
    assert (issue.code, issue.location) == ("SERVICE_BALANCE", "SVC02")


def test_claim_paid_must_equal_line_payments():
    # Move 5 from line 2's payment to its adjustment: each line balances, the claim does not.
    segments = set_element(REMIT_835, "SVC", 3, "35", occurrence=2)
    segments = set_element(segments, "CAS", 3, "15", occurrence=3)
    segments = set_element(segments, "CLP", 3, "155")
    issue = only(segments)
    assert (issue.code, issue.location) == ("CLAIM_PAID_MISMATCH", "CLP04")


def test_cas_with_several_reasons():
    # One CAS can carry up to six reason/amount/quantity groups: here a 4.00 deductible
    # (reason 1) and a 6.00 copay (reason 3) in place of the single 10.00 copay.
    segments = [("CAS*PR*1*4**3*6" if s == "CAS*PR*3*10" else s) for s in REMIT_835]
    assert codes(segments) == set()


def test_unreadable_adjustment_amount():
    assert codes(set_element(REMIT_835, "CAS", 3, "1O")) == {"INVALID_AMOUNT"}


def test_claim_without_service_lines_balances_on_claim_adjustments():
    segments = REMIT_835[:9] + ["CAS*CO*45*30", "CAS*PR*3*10"] + REMIT_835[14:]
    assert codes(segments) == set()


def test_denied_claim():
    segments = set_element(REMIT_835, "CLP", 2, "4")
    segments = set_element(segments, "CLP", 4, "0")
    segments = set_element(segments, "CLP", 5, "0")
    segments = REMIT_835[:3] + segments[3:9] + ["CAS*CO*50*150"] + segments[14:]
    segments = set_element(segments, "BPR", 2, "0")
    assert codes(segments) == set()


def test_patient_responsibility_should_match_pr_adjustments():
    report = validate(x12(set_element(REMIT_835, "CLP", 5, "25")))
    assert report.codes() == {"PATIENT_RESP_MISMATCH"}
    assert report.is_valid                                  # a warning, not an error


# --- element rules ------------------------------------------------------------------------
@pytest.mark.parametrize("seg, number, value, code", [
    ("CLP", 2, "9", "INVALID_CODE"),
    ("CLP", 1, "", "REQUIRED_ELEMENT"),
    ("CLP", 4, "ten", "INVALID_AMOUNT"),
    ("CAS", 1, "XX", "INVALID_CODE"),
    ("BPR", 1, "Z", "INVALID_CODE"),
    ("BPR", 3, "X", "INVALID_CODE"),
    ("BPR", 4, "CASH", "INVALID_CODE"),
    ("BPR", 16, "20260230", "INVALID_DATE"),
    ("TRN", 2, "", "REQUIRED_ELEMENT"),
])
def test_element_rules(seg, number, value, code):
    assert code in codes(set_element(REMIT_835, seg, number, value))


@pytest.mark.parametrize("status", ["1", "2", "3", "4", "19", "20", "21", "22", "23", "25"])
def test_allowed_claim_statuses(status):
    assert "INVALID_CODE" not in codes(set_element(REMIT_835, "CLP", 2, status))


def test_dtm_date():
    assert codes(insert_after(REMIT_835, "TRN*", "DTM*405*20261301")) == {"INVALID_DATE"}


def test_payee_npi():
    issue = only(set_element(REMIT_835, "N1", 4, "1234567890", qualifier="PE"))
    assert (issue.code, issue.location) == ("INVALID_NPI", "N104")


def test_payee_without_npi_is_not_npi_checked():
    segments = set_element(set_element(REMIT_835, "N1", 3, "FI", qualifier="PE"), "N1", 4, "999999999",
                           qualifier="PE")
    assert codes(segments) == set()
