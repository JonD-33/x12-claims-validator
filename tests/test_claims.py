"""837P rules: one test per rule, changing one thing in a clean claim file."""

import pytest

from x12validator import validate
from tests.helpers import CLAIM_837, insert_after, set_element, without, x12


def codes(segments):
    return validate(x12(segments)).codes()


def only(segments):
    """The single issue a change should cause."""
    report = validate(x12(segments))
    assert len(report.issues) == 1, [str(i) for i in report.issues]
    return report.issues[0]


def test_clean_claim_counts_one_claim():
    report = validate(x12(CLAIM_837))
    assert report.is_valid and report.claims == 1 and report.transactions == ["837P"]


# --- required header, loops and segments ---------------------------------------------
@pytest.mark.parametrize("prefix, code, location", [
    ("BHT*", "MISSING_SEGMENT", "BHT"),
    ("NM1*41*", "MISSING_LOOP", "1000A"),
    ("NM1*40*", "MISSING_LOOP", "1000B"),
    ("NM1*85*", "MISSING_LOOP", "2010AA"),
    ("SBR*", "MISSING_SEGMENT", "SBR"),
    ("NM1*IL*", "MISSING_LOOP", "2010BA"),
    ("NM1*PR*", "MISSING_LOOP", "2010BB"),
    ("HI*", "MISSING_SEGMENT", "HI"),
])
def test_required_parts(prefix, code, location):
    issue = only(without(CLAIM_837, prefix))
    assert (issue.code, issue.location) == (code, location)


def test_claim_without_service_lines():
    segments = CLAIM_837[:15] + CLAIM_837[21:]          # drop both LX loops
    issue = only(segments)
    assert (issue.code, issue.location) == ("MISSING_LOOP", "2400")


def test_file_without_claims():
    segments = CLAIM_837[:13] + CLAIM_837[21:]          # drop CLM, HI and the lines
    assert "MISSING_LOOP" in codes(segments)


def test_service_line_without_sv1():
    issue = only(without(CLAIM_837, "SV1*HC:87880"))
    assert (issue.code, issue.location) == ("MISSING_SEGMENT", "SV1")


def test_service_line_without_date():
    assert only(without(CLAIM_837, "DTP*472", occurrence=2)).code == "MISSING_SEGMENT"


def test_claim_level_date_covers_lines_without_one():
    segments = without(CLAIM_837, "DTP*472")
    segments = insert_after(segments, "HI*", "DTP*472*D8*20260110")
    assert codes(segments) == set()


def test_billing_provider_must_use_npi():
    issue = only(set_element(CLAIM_837, "NM1", 8, "24", qualifier="85"))
    assert (issue.code, issue.location) == ("INVALID_CODE", "NM108")


# --- hierarchy ------------------------------------------------------------------------
def test_missing_billing_provider_level():
    segments = without(without(CLAIM_837, "HL*1*"), "NM1*85*")
    segments = set_element(segments, "HL", 2, "", qualifier="2")
    segments = set_element(segments, "HL", 1, "1", qualifier="2")
    assert "MISSING_LOOP" in codes(segments)


def test_missing_subscriber_level():
    segments = set_element(set_element(CLAIM_837, "HL", 3, "23", qualifier="2"), "HL", 4, "0", qualifier="1")
    assert "MISSING_LOOP" in codes(segments)


def test_hl_ids_must_count_up():
    issue = only(set_element(CLAIM_837, "HL", 1, "3", qualifier="2"))
    assert (issue.code, issue.location) == ("HL_SEQUENCE", "HL01")


def test_subscriber_must_point_to_billing_provider():
    report = validate(x12(set_element(CLAIM_837, "HL", 2, "7", qualifier="2")))
    assert "HL_PARENT" in report.codes()


def test_billing_provider_has_no_parent():
    assert "HL_PARENT" in codes(set_element(CLAIM_837, "HL", 2, "2", qualifier="1"))


def test_unknown_level_code():
    assert "INVALID_CODE" in codes(set_element(CLAIM_837, "HL", 3, "21", qualifier="2"))


@pytest.mark.parametrize("hl, flag", [("1", "0"), ("2", "1")])
def test_child_code_must_match_children(hl, flag):
    issue = only(set_element(CLAIM_837, "HL", 4, flag, qualifier=hl))
    assert (issue.code, issue.location) == ("HL_CHILD_CODE", "HL04")


def test_patient_level_under_subscriber():
    segments = set_element(CLAIM_837, "HL", 4, "1", qualifier="2")
    segments = insert_after(segments, "NM1*PR*", "HL*3*2*23*0", "PAT*19", "NM1*QC*1*TESTPATIENT*SAM",
                            "DMG*D8*20150301*M")
    report = validate(x12(segments))
    assert report.is_valid, [str(i) for i in report.issues]


def test_patient_level_needs_patient_name():
    segments = set_element(CLAIM_837, "HL", 4, "1", qualifier="2")
    segments = insert_after(segments, "NM1*PR*", "HL*3*2*23*0", "PAT*19")
    assert "MISSING_LOOP" in codes(segments)


def test_claim_under_billing_provider_is_rejected():
    segments = CLAIM_837[:8] + CLAIM_837[13:21] + CLAIM_837[21:]   # no subscriber level at all
    assert "UNEXPECTED_SEGMENT" in codes(segments)


# --- claim totals ---------------------------------------------------------------------
def test_claim_total_must_equal_line_charges():
    issue = only(set_element(CLAIM_837, "CLM", 2, "140"))
    assert (issue.code, issue.location) == ("CLAIM_TOTAL_MISMATCH", "CLM02")
    assert "140.00" in issue.message and "150.00" in issue.message


def test_claim_total_with_cents():
    segments = set_element(CLAIM_837, "CLM", 2, "150.30")
    segments = set_element(segments, "SV1", 2, "100.10")
    segments = set_element(segments, "SV1", 2, "50.20", occurrence=2)
    assert codes(segments) == set()


def test_claim_total_not_compared_when_a_line_amount_is_unreadable():
    assert codes(set_element(CLAIM_837, "SV1", 2, "ABC")) == {"INVALID_AMOUNT"}


@pytest.mark.parametrize("seg, number, value, code", [
    ("CLM", 1, "", "REQUIRED_ELEMENT"),
    ("CLM", 2, "1,50", "INVALID_AMOUNT"),
    ("SV1", 3, "XX", "INVALID_CODE"),
    ("SV1", 4, "0", "INVALID_QUANTITY"),
    ("SV1", 4, "-1", "INVALID_QUANTITY"),
    ("SBR", 1, "Z", "INVALID_CODE"),
    ("DMG", 3, "X", "INVALID_CODE"),
    ("NM1", 2, "3", "INVALID_CODE"),
])
def test_element_rules(seg, number, value, code):
    assert code in codes(set_element(CLAIM_837, seg, number, value))


# --- CLM05 ------------------------------------------------------------------------------
@pytest.mark.parametrize("value, location", [("1:B:1", "CLM05-1"), ("11:B:5", "CLM05-3")])
def test_place_of_service_and_frequency(value, location):
    issue = only(set_element(CLAIM_837, "CLM", 5, value))
    assert (issue.code, issue.location) == ("INVALID_CODE", location)


@pytest.mark.parametrize("frequency", ["1", "7", "8"])
def test_allowed_frequency_codes(frequency):
    assert codes(set_element(CLAIM_837, "CLM", 5, f"11:B:{frequency}")) == set()


# --- diagnoses and pointers ------------------------------------------------------------
def test_first_diagnosis_must_be_principal():
    issue = only(set_element(CLAIM_837, "HI", 1, "ABF:J0300"))
    assert (issue.code, issue.location) == ("INVALID_CODE", "HI01-1")


def test_later_diagnoses_are_other():
    assert only(set_element(CLAIM_837, "HI", 2, "ABK:R509")).location == "HI02-1"


@pytest.mark.parametrize("code", ["J03.00", "0300", "j0300"])
def test_icd10_format(code):
    issue = only(set_element(CLAIM_837, "HI", 1, f"ABK:{code}"))
    assert (issue.code, issue.location) == ("INVALID_DIAGNOSIS", "HI01-2")


def test_diagnosis_pointer_out_of_range():
    issue = only(set_element(CLAIM_837, "SV1", 7, "1:3"))
    assert (issue.code, issue.location) == ("DIAGNOSIS_POINTER", "SV107-2")


@pytest.mark.parametrize("pointer", ["0", "A"])
def test_diagnosis_pointer_not_a_position(pointer):
    assert only(set_element(CLAIM_837, "SV1", 7, pointer)).code == "DIAGNOSIS_POINTER"


def test_diagnosis_pointer_missing():
    issue = only(set_element(CLAIM_837, "SV1", 7, ""))
    assert (issue.code, issue.location) == ("DIAGNOSIS_POINTER", "SV107")


def test_pointers_up_to_twelve_diagnoses():
    hi = "HI*ABK:J0300*ABF:R509*ABF:R05*ABF:J069"
    segments = set_element([hi if s.startswith("HI*") else s for s in CLAIM_837], "SV1", 7, "4:3:2:1")
    assert codes(segments) == set()


# --- procedures -------------------------------------------------------------------------
@pytest.mark.parametrize("value, location", [("ZZ:99213", "SV101-1"), ("HC:9921", "SV101-2"),
                                             ("HC:99213X", "SV101-2")])
def test_procedure_code(value, location):
    issue = only(set_element(CLAIM_837, "SV1", 1, value))
    assert (issue.code, issue.location) == ("INVALID_CODE", location)


def test_procedure_with_modifier():
    assert codes(set_element(CLAIM_837, "SV1", 1, "HC:99213:25")) == set()


# --- dates ------------------------------------------------------------------------------
@pytest.mark.parametrize("value", ["20260231", "2026011", "20261301"])
def test_service_date_must_be_real(value):
    issue = only(set_element(CLAIM_837, "DTP", 3, value))
    assert (issue.code, issue.location) == ("INVALID_DATE", "DTP03")


def test_service_date_range():
    segments = set_element(set_element(CLAIM_837, "DTP", 2, "RD8"), "DTP", 3, "20260105-20260110")
    assert codes(segments) == set()


def test_reversed_service_date_range():
    segments = set_element(set_element(CLAIM_837, "DTP", 2, "RD8"), "DTP", 3, "20260110-20260105")
    assert only(segments).code == "INVALID_DATE"


def test_date_format_qualifier():
    assert "INVALID_CODE" in codes(set_element(CLAIM_837, "DTP", 2, "D6"))


def test_service_date_after_file_creation():
    issue = only(set_element(CLAIM_837, "DTP", 3, "20260116"))
    assert issue.code == "FUTURE_DATE"


def test_service_date_on_file_creation_day_is_fine():
    assert codes(set_element(CLAIM_837, "DTP", 3, "20260115")) == set()


def test_service_before_birth():
    issue = only(set_element(set_element(CLAIM_837, "DMG", 2, "20260111"), "DTP", 3, "20260111",
                             occurrence=2))
    assert issue.code == "BIRTH_AFTER_SERVICE" and "line 1" in issue.message


def test_service_on_birth_day_is_fine():
    segments = set_element(CLAIM_837, "DMG", 2, "20260110")
    assert codes(segments) == set()


def test_birth_date_must_be_real():
    assert codes(set_element(CLAIM_837, "DMG", 2, "19850230")) == {"INVALID_DATE"}


def test_creation_date_in_bht():
    assert codes(set_element(CLAIM_837, "BHT", 4, "20260132")) == {"INVALID_DATE"}


# --- NPI and duplicates -------------------------------------------------------------------
@pytest.mark.parametrize("npi", ["1234567890", "123456789", "ABCDEFGHIJ"])
def test_billing_provider_npi(npi):
    issue = only(set_element(CLAIM_837, "NM1", 9, npi, qualifier="85"))
    assert (issue.code, issue.location) == ("INVALID_NPI", "NM109")


def test_rendering_provider_npi_is_checked_too():
    segments = insert_after(CLAIM_837, "HI*", "NM1*82*1*CAREFUL*JORDAN****XX*1234567801")
    assert codes(segments) == {"INVALID_NPI"}


def test_duplicate_claim_id_is_a_warning():
    claim = CLAIM_837[13:21]
    segments = insert_after(CLAIM_837, "DTP*472", *claim, occurrence=2)
    report = validate(x12(segments))
    assert report.codes() == {"DUPLICATE_CLAIM_ID"} and report.is_valid
    assert report.claims == 2


# --- duplicate service lines ----------------------------------------------------------------
def _second_line_as(procedure, date="20260110"):
    """The clean claim with line 2 changed to ``procedure`` on ``date`` (line 1 is HC:99213 on 20260110)."""
    segments = set_element(CLAIM_837, "SV1", 1, procedure, occurrence=2)
    return set_element(segments, "DTP", 3, date, qualifier="472", occurrence=2)


def test_same_procedure_same_date_is_a_duplicate_line_warning():
    report = validate(x12(_second_line_as("HC:99213")))
    assert report.codes() == {"DUPLICATE_SERVICE_LINE"} and report.is_valid
    issue = report.issues[0]
    assert (issue.severity, issue.location, issue.segment) == ("warning", "SV101", 20)
    assert "line 2" in issue.message and "line 1" in issue.message and "2026-01-10" in issue.message


@pytest.mark.parametrize("procedure, date", [
    ("HC:99213", "20260111"),          # same code, the next day
    ("HC:99214", "20260110"),          # different code, same day
    ("HC:99213:76", "20260110"),       # repeat procedure modifier
    ("HC:99213:25", "20260110"),       # any other modifier makes it a different service
])
def test_not_a_duplicate_line(procedure, date):
    assert codes(_second_line_as(procedure, date)) == set()


def test_modifier_order_does_not_hide_a_duplicate():
    segments = set_element(CLAIM_837, "SV1", 1, "HC:99213:25:59", occurrence=1)
    segments = set_element(segments, "SV1", 1, "HC:99213:59:25", occurrence=2)
    assert codes(segments) == {"DUPLICATE_SERVICE_LINE"}


def test_date_range_and_single_day_are_different_dates():
    segments = _second_line_as("HC:99213")
    segments = set_element(segments, "DTP", 2, "RD8", qualifier="472", occurrence=2)
    segments = set_element(segments, "DTP", 3, "20260110-20260111", qualifier="472", occurrence=2)
    assert codes(segments) == set()


def test_duplicate_found_with_claim_level_date():
    segments = without(_second_line_as("HC:99213"), "DTP*472")
    segments = insert_after(segments, "HI*", "DTP*472*D8*20260110")
    assert codes(segments) == {"DUPLICATE_SERVICE_LINE"}


def test_third_copy_points_back_to_the_first_line():
    segments = insert_after(_second_line_as("HC:99213"), "DTP*472", "LX*3",
                            "SV1*HC:99213*100*UN*1***1", "DTP*472*D8*20260110", occurrence=2)
    segments = set_element(segments, "CLM", 2, "250")
    report = validate(x12(segments))
    assert [i.code for i in report.issues] == ["DUPLICATE_SERVICE_LINE"] * 2
    assert all("the same as line 1" in i.message for i in report.issues)


def test_same_line_on_two_different_claims_is_not_a_duplicate_line():
    claim = [s.replace("PT1001", "PT1009") for s in CLAIM_837[13:21]]
    segments = insert_after(CLAIM_837, "DTP*472", *claim, occurrence=2)
    assert codes(segments) == set()


def test_empty_hi_element_is_skipped():
    segments = [("HI*ABK:J0300**ABF:R509" if s.startswith("HI*") else s) for s in CLAIM_837]
    assert codes(segments) == set()


def test_missing_procedure_is_only_reported_once():
    assert only(set_element(CLAIM_837, "SV1", 1, "")).code == "REQUIRED_ELEMENT"
