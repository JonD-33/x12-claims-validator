# Test Plan: X12 Claims Validator

## 1. Objective

Show that the validator accepts well-formed 837P claim and 835 remittance files and rejects each
kind of defect listed in [RULES.md](RULES.md), naming the right segment and element every time.

## 2. Scope

**In scope:** parsing (separators read from the ISA, line endings, composites), the envelope
(control numbers, counts, trailers), 837P loops and claim rules, 835 balancing, every rule in
RULES.md, the command line (exit codes, JSON, strict mode, folders) and the Python API.

**Out of scope:** 837I and 837D claims, other transactions (270/271, 276/277, 999), lookups
against the full CPT, HCPCS and ICD-10 code sets, payer-specific companion guide rules, and
performance with very large files.

## 3. Approach

| Level | What | Where |
|---|---|---|
| Unit: parser | Separators, line endings, custom separators, BOM, composites, unreadable input | `tests/test_parser.py` (23) |
| Unit: values | Amounts, dates, times, NPI check digit, ICD-10 format, with boundaries | `tests/test_values.py` (59) |
| Unit: envelope | One rule per test on ISA/IEA, GS/GE, ST/SE | `tests/test_envelope.py` (32) |
| Unit: 837P | One rule per test, changing a single element of a clean claim | `tests/test_claims.py` (85) |
| Unit: 835 | Required parts, balancing at each level, code tables | `tests/test_remittance.py` (40) |
| End to end: samples | Each sample gives the expected verdict and exactly the expected code | `tests/test_samples.py` (25) |
| System: CLI | Exit codes 0/1/2, JSON, strict, folder search, `python -m` | `tests/test_cli.py` (8) |

**Techniques used**

- **Equivalence partitioning:** valid and invalid classes for each code table (CLM05-3, CLP02, CAS01, BPR04).
- **Boundary value analysis:** service date on the file's creation day (passes) and the day after (fails); service on the birth day (passes) and the day before (fails); leap days `20000229` and `19990229`; times `2359` and `2400`; an NPI with the right check digit and one off; diagnosis pointer at the last code and one past it; the same procedure twice on one day (warning) and on the next day (no warning).
- **Decision table:** 835 balancing at service, claim and payment level, each broken on its own, plus claim-level CAS and PLB adjustments that make an otherwise wrong total balance.
- **Negative testing:** empty text, a file that isn't X12 (an HL7 message), repeated or alphanumeric separators, lowercase segment IDs, missing trailers, segments outside their envelope.
- **Mutation check:** the claim total, NPI check digit, SE segment count, claim balance and duplicate service line checks were switched off one at a time to confirm tests fail.

## 4. Test data

Synthetic only. Four valid samples: a two-line office visit claim, a file with two subscribers
where one claim is for a child on a parent's plan (HL level 23, a date range), the 835 that pays
the office visit claim and denies another, and an 835 with a PLB provider adjustment. Nineteen
invalid samples, each broken in exactly one way.

## 5. Environment

Python 3.10+ on Windows and Linux. CI runs Windows and Ubuntu with Python 3.10 and 3.13.

## 6. Entry and exit criteria

- **Entry:** package imports and the sample folder is present.
- **Exit:** all tests pass, code coverage is at least 90%, and every invalid sample fails for its expected reason only.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Git changes line endings in samples | `.gitattributes` marks `*.x12` as `-text`; the parser also ignores line breaks after segments |
| Real files use other separators | Separators are read from the ISA, and tests cover `|`, `>` and a line break as terminator |
| Payers add their own rules | Rules stick to the HIPAA 5010 base guides; unknown versions are warnings, not errors |
| A rule is silently broken | One test per rule plus the mutation check |
