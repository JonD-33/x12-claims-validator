# Rule Catalogue

Each issue has a **code** (stable, good for filtering), a **severity**, the **segment position**
in the file (ISA is segment 1) and a **location** in X12 notation: `CLM02` is the 2nd element of
the CLM segment, and `CLM05-3` is the 3rd component of `CLM05`. Missing loops use the loop ID from
the implementation guide, like `2010BB`. Errors make a file fail. Warnings are reported but the
file still passes unless `--strict` is used.

## File and envelope

| Code | Severity | Rule |
|---|---|---|
| `PARSE_ERROR` | error | Text can't be read as X12: empty, doesn't start with ISA, ISA too short, separators repeated or alphanumeric, or a bad segment ID |
| `ISA_FORMAT` | error | An ISA element isn't its fixed width (ISA06 must be 15 characters, and so on), or ISA13 isn't 9 digits |
| `INVALID_DATE` | error | ISA09 isn't a real YYMMDD date, or GS04 isn't a real CCYYMMDD date |
| `INVALID_TIME` | error | ISA10 or GS05 isn't a real time |
| `UNKNOWN_VERSION` | warning | ISA12 isn't `00501` (HIPAA 5010) |
| `INVALID_CODE` | error | ISA15 usage indicator isn't `P` (production) or `T` (test) |
| `MISSING_TRAILER` | error | A transaction set has no SE, a group has no GE, or the interchange has no IEA |
| `UNEXPECTED_SEGMENT` | error | A segment outside of an ST/SE set, after IEA, an ST outside a group, a GE without a GS, or a second ISA |
| `CONTROL_NUMBER_MISMATCH` | error | IEA02 ≠ ISA13, GE02 ≠ GS06, or SE02 ≠ ST02 (leading zeros are ignored) |
| `GROUP_COUNT` | error | IEA01 isn't the number of GS/GE groups |
| `TRANSACTION_COUNT` | error | GE01 isn't the number of ST/SE sets in the group |
| `SEGMENT_COUNT` | error | SE01 isn't the number of segments from ST to SE, both included |
| `DUPLICATE_CONTROL_NUMBER` | error | Two transaction sets in one group share an ST02 |
| `REQUIRED_ELEMENT` | error | GS01, GS06, GS08, ST01, ST02 or ST03 is empty |
| `UNSUPPORTED_TRANSACTION` | error | ST01 + ST03 isn't `837 005010X222A1` or `835 005010X221A1` |
| `VERSION_MISMATCH` | error | ST03 isn't the same as GS08 |
| `FUNCTIONAL_ID_MISMATCH` | error | An 837 isn't in a `GS*HC` group, or an 835 isn't in a `GS*HP` group |

## 837P professional claim

### Loops and hierarchy

| Code | Location | Rule |
|---|---|---|
| `MISSING_SEGMENT` | BHT | No BHT (beginning of hierarchical transaction) |
| `MISSING_LOOP` | 1000A / 1000B | No submitter (`NM1*41`) or receiver (`NM1*40`) |
| `MISSING_LOOP` | 2000A / 2000B | No billing provider level (`HL` code 20) or subscriber level (code 22) |
| `MISSING_LOOP` | 2010AA | Billing provider level has no `NM1*85` |
| `INVALID_CODE` | NM108 | Billing provider isn't identified by NPI (`NM108` must be `XX`) |
| `MISSING_SEGMENT` | SBR | Subscriber level has no SBR |
| `MISSING_LOOP` | 2010BA / 2010BB | Subscriber level has no subscriber name (`NM1*IL`) or payer name (`NM1*PR`) |
| `MISSING_LOOP` | 2010CA | Patient level (code 23) has no patient name (`NM1*QC`) |
| `MISSING_LOOP` | 2300 | The file has no claims |
| `MISSING_LOOP` | 2400 | A claim has no service lines |
| `MISSING_SEGMENT` | HI | A claim has no diagnosis codes |
| `MISSING_SEGMENT` | SV1 / DTP | A service line has no SV1, or no date of service (`DTP*472`) on the line or the claim |
| `UNEXPECTED_SEGMENT` | CLM | A claim sits directly under the billing provider |
| `HL_SEQUENCE` | HL01 | HL IDs don't count 1, 2, 3... |
| `HL_PARENT` | HL02 | A subscriber doesn't point to a billing provider, a patient doesn't point to a subscriber, or a billing provider has a parent |
| `HL_CHILD_CODE` | HL04 | HL04 says `1` (has children) or `0` (none) but the file says otherwise |
| `INVALID_CODE` | HL03 | Level code isn't 20, 22 or 23 |

### Claim rules

| Code | Severity | Location | Rule |
|---|---|---|---|
| `CLAIM_TOTAL_MISMATCH` | error | CLM02 | Total claim charge isn't the sum of the SV102 line charges |
| `INVALID_CODE` | error | CLM05-1 | Place of service isn't 2 digits |
| `INVALID_CODE` | error | CLM05-3 | Frequency code isn't 1 (original), 7 (replacement) or 8 (void) |
| `INVALID_CODE` | error | HI01-1, HI02-1... | First diagnosis isn't qualified `ABK` (principal), or a later one isn't `ABF` (other) |
| `INVALID_DIAGNOSIS` | error | HI01-2... | Code isn't ICD-10-CM shaped: letter, digit, then 1 to 5 letters or digits, no decimal point |
| `DIAGNOSIS_POINTER` | error | SV107 | A service line has no diagnosis pointer, or a pointer isn't a position of one of the claim's diagnoses |
| `INVALID_CODE` | error | SV101-1 / SV101-2 | Procedure qualifier isn't HC, ER, IV or WK, or the code isn't 5 letters or digits |
| `INVALID_DATE` | error | DTP03 | Date isn't real for its DTP02 format (`D8` one date, `RD8` a range that doesn't end before it starts) |
| `FUTURE_DATE` | error | DTP03 | Date of service is after the file was created (GS04) |
| `BIRTH_AFTER_SERVICE` | error | DTP03 | Date of service is before the patient's birth date (DMG02) |
| `DUPLICATE_CLAIM_ID` | warning | CLM01 | The same claim ID appears twice in one transaction set |
| `DUPLICATE_SERVICE_LINE` | warning | SV101 | Two service lines of one claim bill the same procedure code with the same modifiers (in any order) on the same date of service. Payers usually deny the second line as a duplicate; a real repeat is told apart with a modifier such as 76, 77 or 91. A warning, not an error, because the file is still well formed |

### Element rules

| Element | Name | Required | Check |
|---|---|---|---|
| BHT04 | Transaction Set Creation Date | yes | real CCYYMMDD date |
| SBR01 | Payer Responsibility Sequence | yes | A–H, P, S, T, U |
| DMG02 | Date of Birth | yes | real CCYYMMDD date |
| DMG03 | Gender | | F, M, U |
| CLM01 | Patient Control Number | yes | |
| CLM02 | Total Claim Charge | yes | amount |
| CLM05 | Place of Service / Frequency | yes | see claim rules |
| SV101 | Procedure Code | yes | see claim rules |
| SV102 | Line Charge | yes | amount |
| SV103 | Unit of Measure | yes | UN, MJ |
| SV104 | Service Unit Count | yes | number above zero |
| DTP02 | Date Format | yes | D8, RD8 |
| DTP03 | Date | yes | see claim rules |
| NM101 | Entity Identifier | yes | |
| NM102 | Entity Type | yes | 1 (person), 2 (organisation) |

## 835 remittance advice

| Code | Severity | Location | Rule |
|---|---|---|---|
| `MISSING_SEGMENT` | error | BPR / TRN | No payment information or no check/EFT trace number |
| `MISSING_LOOP` | error | 1000A / 1000B | No payer (`N1*PR`) or payee (`N1*PE`) |
| `SERVICE_BALANCE` | error | SVC02 | Line charge − line paid ≠ the line's CAS adjustments |
| `CLAIM_BALANCE` | error | CLP03 | Claim charge − claim paid ≠ claim CAS + all line CAS adjustments |
| `CLAIM_PAID_MISMATCH` | error | CLP04 | Claim paid ≠ the sum of its lines' SVC03 |
| `PAYMENT_TOTAL_MISMATCH` | error | BPR02 | Total payment ≠ sum of CLP04 − sum of PLB provider adjustments |
| `PATIENT_RESP_MISMATCH` | warning | CLP05 | Patient responsibility ≠ the sum of group `PR` adjustments |
| `INVALID_AMOUNT` | error | CASnn / PLBnn | An adjustment amount isn't a number |

### Element rules

| Element | Name | Required | Check |
|---|---|---|---|
| BPR01 | Transaction Handling Code | yes | C, D, H, I, P, U, X |
| BPR02 | Total Provider Payment | yes | amount |
| BPR03 | Credit/Debit Flag | yes | C, D |
| BPR04 | Payment Method | yes | ACH, BOP, CHK, FWT, NON |
| BPR16 | Payment Effective Date | yes | real CCYYMMDD date |
| TRN02 | Check or EFT Trace Number | yes | |
| CLP01 | Patient Control Number | yes | |
| CLP02 | Claim Status | yes | 1, 2, 3, 4, 19, 20, 21, 22, 23, 25 |
| CLP03 / CLP04 | Charge / Paid | yes | amount |
| CLP05 | Patient Responsibility | | amount |
| SVC01 | Procedure Code | yes | |
| SVC02 / SVC03 | Line Charge / Paid | yes | amount |
| CAS01 | Adjustment Group | yes | CO, PR, OA, PI |
| DTM02 | Date | yes | real CCYYMMDD date |

## Both transactions

| Code | Location | Rule |
|---|---|---|
| `INVALID_NPI` | NM109 / N104 | A provider identified as `XX` doesn't have a 10-digit NPI with a correct Luhn check digit (computed with the 80840 prefix, as CMS does) |
| `REQUIRED_ELEMENT` | any | A required element from the tables above is empty |
| `INVALID_AMOUNT` | any | An amount isn't a plain decimal number (no commas, no currency sign) |
| `INVALID_QUANTITY` | SV104 | A unit count isn't a number above zero |
| `INVALID_CODE` | any | A code isn't in its table |
