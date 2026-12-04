# Test Results

## Latest run

| Item | Value |
|---|---|
| Date | 2026-12-03 |
| Environment | Linux, Python 3.13, pytest 9.1, pytest-cov 7 (also run on Python 3.10) |
| Result | **272 passed · 0 failed** in under 1 second |
| Code coverage | **99%** (statements) |

| Suite | Tests | Passed |
|---|---|---|
| Parser | 23 | 23 |
| Values | 59 | 59 |
| Envelope | 32 | 32 |
| 837P claims | 85 | 85 |
| 835 remittance | 40 | 40 |
| Sample files | 25 | 25 |
| Command line | 8 | 8 |

Windows results come from the GitHub Actions run (see the badge on the README).

## Sample files

| File | Expected | Result |
|---|---|---|
| valid/837p_office_visit.x12 | pass | pass |
| valid/837p_family_claims.x12 | pass | pass |
| valid/835_remittance.x12 | pass | pass |
| valid/835_with_provider_adjustment.x12 | pass | pass |
| invalid/837_bad_diagnosis_pointer.x12 | `DIAGNOSIS_POINTER` at SV107-2 | caught |
| invalid/837_bad_isa_padding.x12 | `ISA_FORMAT` at ISA06 | caught |
| invalid/837_birth_after_service.x12 | `BIRTH_AFTER_SERVICE` at DTP03 | caught |
| invalid/837_claim_total_mismatch.x12 | `CLAIM_TOTAL_MISMATCH` at CLM02 | caught |
| invalid/837_control_number_mismatch.x12 | `CONTROL_NUMBER_MISMATCH` at SE02 | caught |
| invalid/837_future_service_date.x12 | `FUTURE_DATE` at DTP03 | caught |
| invalid/837_hl_out_of_sequence.x12 | `HL_SEQUENCE` at HL01 | caught |
| invalid/837_invalid_npi.x12 | `INVALID_NPI` at NM109 | caught |
| invalid/837_invalid_service_date.x12 | `INVALID_DATE` at DTP03 | caught |
| invalid/837_missing_diagnosis.x12 | `MISSING_SEGMENT` HI | caught |
| invalid/837_missing_group_trailer.x12 | `MISSING_TRAILER` GE | caught |
| invalid/837_missing_payer_loop.x12 | `MISSING_LOOP` 2010BB | caught |
| invalid/837_wrong_segment_count.x12 | `SEGMENT_COUNT` at SE01 | caught |
| invalid/835_claim_out_of_balance.x12 | `CLAIM_BALANCE` at CLP03 | caught |
| invalid/835_invalid_claim_status.x12 | `INVALID_CODE` at CLP02 | caught |
| invalid/835_payment_total_mismatch.x12 | `PAYMENT_TOTAL_MISMATCH` at BPR02 | caught |
| invalid/835_service_out_of_balance.x12 | `SERVICE_BALANCE` at SVC02 | caught |
| invalid/835_wrong_functional_group.x12 | `FUNCTIONAL_ID_MISMATCH` at GS01 | caught |
| invalid/not_x12.x12 | `PARSE_ERROR` | caught |

## Mutation check

| Check switched off | Tests that failed |
|---|---|
| Claim total (CLM02) | 3 |
| NPI check digit | 6 |
| SE01 segment count | 3 |
| Claim balance (CLP03) | 2 |
| Duplicate service line | 4 |
