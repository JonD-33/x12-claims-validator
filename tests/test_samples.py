"""Every sample file gives the expected verdict, and each invalid sample names its problem."""

from pathlib import Path

import pytest

from x12validator import validate

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

EXPECTED_INVALID = {
    "835_claim_out_of_balance.x12": "CLAIM_BALANCE",
    "835_invalid_claim_status.x12": "INVALID_CODE",
    "835_payment_total_mismatch.x12": "PAYMENT_TOTAL_MISMATCH",
    "835_service_out_of_balance.x12": "SERVICE_BALANCE",
    "835_wrong_functional_group.x12": "FUNCTIONAL_ID_MISMATCH",
    "837_bad_diagnosis_pointer.x12": "DIAGNOSIS_POINTER",
    "837_bad_isa_padding.x12": "ISA_FORMAT",
    "837_birth_after_service.x12": "BIRTH_AFTER_SERVICE",
    "837_claim_total_mismatch.x12": "CLAIM_TOTAL_MISMATCH",
    "837_control_number_mismatch.x12": "CONTROL_NUMBER_MISMATCH",
    "837_future_service_date.x12": "FUTURE_DATE",
    "837_hl_out_of_sequence.x12": "HL_SEQUENCE",
    "837_invalid_npi.x12": "INVALID_NPI",
    "837_invalid_service_date.x12": "INVALID_DATE",
    "837_missing_diagnosis.x12": "MISSING_SEGMENT",
    "837_missing_group_trailer.x12": "MISSING_TRAILER",
    "837_missing_payer_loop.x12": "MISSING_LOOP",
    "837_wrong_segment_count.x12": "SEGMENT_COUNT",
    "not_x12.x12": "PARSE_ERROR",
}


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig")


@pytest.mark.parametrize("path", sorted((SAMPLES / "valid").glob("*.x12")), ids=lambda p: p.name)
def test_valid_samples_pass_cleanly(path):
    report = validate(_read(path))
    assert report.is_valid, [str(i) for i in report.issues]
    assert report.warnings == []
    assert report.claims >= 1


@pytest.mark.parametrize("name, code", sorted(EXPECTED_INVALID.items()))
def test_invalid_samples_fail_for_the_right_reason(name, code):
    report = validate(_read(SAMPLES / "invalid" / name))
    assert not report.is_valid
    assert report.codes() == {code}, [str(i) for i in report.issues]


def test_every_invalid_sample_is_listed():
    on_disk = {p.name for p in (SAMPLES / "invalid").glob("*.x12")}
    assert on_disk == set(EXPECTED_INVALID)


def test_remittance_pays_the_office_visit_claim():
    """The sample 835 answers the sample 837: same claim ID, same total charge."""
    claim = _read(SAMPLES / "valid" / "837p_office_visit.x12")
    remit = _read(SAMPLES / "valid" / "835_remittance.x12")
    assert "CLM*PT1001*150*" in claim
    assert "CLP*PT1001*1*150*" in remit
