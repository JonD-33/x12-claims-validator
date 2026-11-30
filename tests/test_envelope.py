"""ISA/IEA, GS/GE and ST/SE: control numbers match, counts are right, nothing is missing."""

import pytest

from x12validator import validate
from tests.helpers import CLAIM_837, REMIT_835, insert_after, set_element, without, x12


def codes(segments, recount=True):
    return validate(x12(segments, recount=recount)).codes()


def test_clean_files_have_no_issues():
    for segments in (CLAIM_837, REMIT_835):
        report = validate(x12(segments))
        assert report.is_valid, [str(i) for i in report.issues]
        assert report.warnings == []


# --- ISA -------------------------------------------------------------------------------
def test_isa_element_too_short():
    bad = [CLAIM_837[0].replace("MAPLECLINIC    ", "MAPLECLINIC   ")] + CLAIM_837[1:]
    report = validate(x12(bad))
    assert report.codes() == {"ISA_FORMAT"}
    assert report.issues[0].location == "ISA06"


def test_isa_control_number_must_be_digits():
    bad = [CLAIM_837[0].replace("000000101", "00000010A")] + CLAIM_837[1:]
    assert "ISA_FORMAT" in codes(bad)


def test_isa_date_and_time():
    assert "INVALID_DATE" in codes([CLAIM_837[0].replace("*260115*", "*261315*")] + CLAIM_837[1:])
    assert "INVALID_TIME" in codes([CLAIM_837[0].replace("*1200*", "*2500*")] + CLAIM_837[1:])


def test_usage_indicator():
    assert "INVALID_CODE" in codes([CLAIM_837[0].replace("*0*T*", "*0*X*")] + CLAIM_837[1:])
    assert codes([CLAIM_837[0].replace("*0*T*", "*0*P*")] + CLAIM_837[1:]) == set()


def test_unknown_interchange_version_is_a_warning():
    report = validate(x12([CLAIM_837[0].replace("*00501*", "*00401*")] + CLAIM_837[1:]))
    assert report.codes() == {"UNKNOWN_VERSION"}
    assert report.is_valid


# --- control numbers -----------------------------------------------------------------
@pytest.mark.parametrize("seg, number, location", [
    ("IEA", 2, "IEA02"), ("GE", 2, "GE02"), ("SE", 2, "SE02"),
])
def test_trailer_control_number_must_match_header(seg, number, location):
    report = validate(x12(set_element(CLAIM_837, seg, number, "999999998")))
    assert report.codes() == {"CONTROL_NUMBER_MISMATCH"}
    assert report.issues[0].location == location


def test_leading_zeros_do_not_matter():
    assert codes(set_element(CLAIM_837, "GE", 2, "0101")) == set()


def test_duplicate_transaction_control_number():
    second = CLAIM_837[2:22]                     # ST ... SE again, same ST02
    doubled = CLAIM_837[:22] + second + CLAIM_837[22:]
    doubled = set_element(doubled, "GE", 1, "2")
    assert codes(doubled) == {"DUPLICATE_CONTROL_NUMBER"}


# --- counts --------------------------------------------------------------------------
def test_se_segment_count():
    report = validate(x12(set_element(CLAIM_837, "SE", 1, "19"), recount=False))
    assert report.codes() == {"SEGMENT_COUNT"}
    assert "says 19 segments but there are 20" in report.issues[0].message


def test_se_count_must_be_a_number():
    assert codes(set_element(CLAIM_837, "SE", 1, "X"), recount=False) == {"SEGMENT_COUNT"}


def test_ge_transaction_count():
    assert codes(set_element(CLAIM_837, "GE", 1, "2")) == {"TRANSACTION_COUNT"}


def test_iea_group_count():
    assert codes(set_element(CLAIM_837, "IEA", 1, "3")) == {"GROUP_COUNT"}


def test_two_transactions_in_one_group():
    second = [s.replace("0001", "0002").replace("PT1001", "PT2001") for s in CLAIM_837[2:22]]
    doubled = set_element(CLAIM_837[:22] + second + CLAIM_837[22:], "GE", 1, "2")
    report = validate(x12(doubled))
    assert report.is_valid, [str(i) for i in report.issues]
    assert report.transactions == ["837P", "837P"] and report.claims == 2


# --- missing or misplaced segments ---------------------------------------------------
@pytest.mark.parametrize("prefix, trailer", [("SE*", "SE"), ("GE*", "GE"), ("IEA*", "IEA")])
def test_missing_trailer(prefix, trailer):
    report = validate(x12(without(CLAIM_837, prefix)))
    assert report.codes() == {"MISSING_TRAILER"}
    assert report.issues[0].location == trailer


def test_missing_se_and_ge_at_end_of_file():
    report = validate(x12(CLAIM_837[:-3]))      # file cut off before SE
    assert report.codes() == {"MISSING_TRAILER"}
    assert [i.location for i in report.issues] == ["IEA", "GE", "SE"]     # sorted by file position


def test_new_group_before_ge():
    segments = without(CLAIM_837, "GE*")
    segments = insert_after(segments, "SE*", *CLAIM_837[1:23])      # a second GS ... GE
    report = validate(x12(set_element(segments, "IEA", 1, "2")))
    assert "MISSING_TRAILER" in report.codes()


def test_segment_after_iea():
    assert codes(CLAIM_837 + ["NM1*41*2*EXTRA"]) == {"UNEXPECTED_SEGMENT"}


def test_segment_between_transactions():
    assert codes(insert_after(CLAIM_837, "SE*", "REF*EI*999999999")) == {"UNEXPECTED_SEGMENT"}


def test_st_outside_a_group():
    segments = without(without(CLAIM_837, "GS*"), "GE*")
    segments = set_element(segments, "IEA", 1, "0")
    assert "UNEXPECTED_SEGMENT" in codes(segments)


def test_ge_without_gs():
    assert "UNEXPECTED_SEGMENT" in codes(insert_after(CLAIM_837, "GE*", "GE*1*101"))


def test_second_isa():
    assert "UNEXPECTED_SEGMENT" in codes(insert_after(CLAIM_837, "GE*", CLAIM_837[0]))


# --- transaction type ----------------------------------------------------------------
def test_required_st_and_gs_elements():
    assert "REQUIRED_ELEMENT" in codes(set_element(CLAIM_837, "ST", 2, ""))
    assert "REQUIRED_ELEMENT" in codes(set_element(CLAIM_837, "GS", 6, ""))


def test_unsupported_transaction():
    segments = set_element(set_element(CLAIM_837, "ST", 3, "005010X223A2"), "GS", 8, "005010X223A2")
    report = validate(x12(segments))
    assert report.codes() == {"UNSUPPORTED_TRANSACTION"}     # 837 institutional is not checked
    assert report.transactions == []


def test_st03_must_match_gs08():
    assert "VERSION_MISMATCH" in codes(set_element(CLAIM_837, "GS", 8, "005010X221A1"))


def test_functional_group_must_fit_transaction():
    assert codes(set_element(REMIT_835, "GS", 1, "HC")) == {"FUNCTIONAL_ID_MISMATCH"}
    assert codes(set_element(CLAIM_837, "GS", 1, "HP")) == {"FUNCTIONAL_ID_MISMATCH"}


def test_group_date_and_time():
    assert "INVALID_DATE" in codes(set_element(CLAIM_837, "GS", 4, "20260132"))
    assert "INVALID_TIME" in codes(set_element(CLAIM_837, "GS", 5, "1299"))


def test_issues_point_at_the_segment_position():
    report = validate(x12(set_element(CLAIM_837, "SE", 2, "0002")))
    assert report.issues[0].segment == 22                   # SE is the 22nd segment of the file
