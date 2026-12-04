# X12 Claims Validator

![tests](https://github.com/JonD-33/x12-claims-validator/actions/workflows/tests.yml/badge.svg)

A Python tool that reads **X12 837P** claim files and **835** payment files and flags broken
envelopes, missing loops, claims that don't add up, payments that don't balance, bad dates and
invalid NPIs, with the exact segment and element that's wrong (for example `seg 21 CLM02`).

A passion project for digging into how claims and payments really move between a clinic and a
health plan.

**272 tests · 272 passing · 99% code coverage · no third-party runtime dependencies**

```text
> python -m x12validator samples\invalid\835_service_out_of_balance.x12
FAIL  samples\invalid\835_service_out_of_balance.x12  835  2 claims  (1 errors, 0 warnings)
      ERROR   seg 23   SVC02     SERVICE_BALANCE          claim PT1001 line 2: charge 55.00 - paid 40.00 = 15.00, but its adjustments (CAS) add up to 10.00

0 of 1 files passed
```

## Why this matters in healthcare

When a doctor's office bills a health plan, it doesn't send a form. It sends an **837**, a text
file in the X12 format that HIPAA requires for claims. Weeks later the plan answers with an
**835** remittance advice that says what it paid for each claim and why the rest wasn't paid.

```text
CLM*PT1001*150***11:B:1*Y*A*Y*Y~       claim PT1001 for $150, office visit (place of service 11)
HI*ABK:J0300*ABF:R509~                 diagnoses: strep throat, fever
LX*1~
SV1*HC:99213*100*UN*1***1:2~           line 1: office visit, $100, points to both diagnoses
DTP*472*D8*20260110~                   date of service
```

A file that is badly formed is rejected by the clearinghouse, and a claim that is well formed but
wrong (a total that doesn't match its lines, a bad NPI, a service date in the future) is denied by
the payer. Either way the clinic waits longer to be paid. On the way back, an 835 that doesn't
balance can't be posted to the patient's account automatically, so someone has to sort it out by
hand.

| Problem in real billing | Rule that catches it |
|---|---|
| Clearinghouse rejects the whole file | `CONTROL_NUMBER_MISMATCH`, `SEGMENT_COUNT`, `MISSING_TRAILER`, `ISA_FORMAT` |
| Payer rejects the claim up front | `CLAIM_TOTAL_MISMATCH`, `INVALID_NPI`, `MISSING_LOOP`, `INVALID_DIAGNOSIS` |
| Line denied for "no diagnosis" | `DIAGNOSIS_POINTER` (SV107 points at a code that isn't there) |
| Line denied as a duplicate | `DUPLICATE_SERVICE_LINE` (same procedure and modifiers billed twice on one date) |
| Claim denied for date problems | `INVALID_DATE`, `FUTURE_DATE`, `BIRTH_AFTER_SERVICE` |
| Payment can't be auto-posted | `SERVICE_BALANCE`, `CLAIM_BALANCE`, `PAYMENT_TOTAL_MISMATCH` |
| Patient billed the wrong amount | `PATIENT_RESP_MISMATCH` (CLP05 vs PR adjustments) |

The full rule list is in [docs/RULES.md](docs/RULES.md).

## Supported files

| Transaction | Guide | What it is |
|---|---|---|
| `837` in a `GS*HC` group | `005010X222A1` | Professional claim (837P): a doctor's office or clinic bills a payer |
| `835` in a `GS*HP` group | `005010X221A1` | Remittance advice: the payer explains what it paid |

One file can hold several groups and transaction sets. Segments can be on one long line or one
per line, and the separators are read from the ISA, so `*`, `|`, `:`, `>` and `~` all work.

## How the checks are organised

| Level | What is checked |
|---|---|
| Envelope | ISA is fixed width, ISA13 = IEA02, GS06 = GE02, ST02 = SE02, SE01/GE01/IEA01 counts, GS01 fits ST01, ST03 = GS08, dates and times |
| 837P loops | Submitter and receiver, billing provider (2000A/2010AA), subscriber (2000B/2010BA/2010BB), optional patient (2000C), claims (2300) with HI and service lines (2400). HL IDs count up and point at the right parent |
| 837P rules | Claim total = sum of line charges, valid ICD-10 codes, diagnosis pointers, procedure codes, dates are real and not in the future or before birth, NPI check digit, no duplicate service lines |
| 835 rules | Service and claim balancing, BPR02 = claims paid minus PLB adjustments, claim status and adjustment group codes, patient responsibility, payee NPI |

## Setup and run (Windows PowerShell)

You need Python 3.10 or newer. These commands call the virtual environment's Python
directly, so they work even when PowerShell blocks scripts like `Activate.ps1`.

```powershell
git clone https://github.com/JonD-33/x12-claims-validator.git
cd x12-claims-validator
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Validate one file, several files, or a whole folder:

```powershell
.venv\Scripts\python.exe -m x12validator samples\valid\837p_office_visit.x12
.venv\Scripts\python.exe -m x12validator samples
.venv\Scripts\python.exe -m x12validator --json samples\invalid\835_payment_total_mismatch.x12
.venv\Scripts\python.exe -m x12validator --strict samples
```

| Option | Effect |
|---|---|
| `--json` | Machine-readable output, for use in a pipeline |
| `--strict` | Warnings also count as failures |

Folders are searched for `.x12`, `.edi`, `.837` and `.835` files.
Exit codes: `0` all files passed, `1` at least one failed, `2` no files or a file couldn't be read.

Run the tests:

```powershell
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe -m pytest --cov=x12validator --cov-report=term-missing
```

Use it from Python:

```python
from x12validator import validate

report = validate(open("claims.x12", encoding="utf-8").read())
print(report.is_valid, report.transactions, report.claims)
for issue in report.issues:
    print(issue.severity, issue.segment, issue.location, issue.code, issue.message)
```

## Project layout

```
x12-claims-validator/
├── x12validator/
│   ├── parser.py      # reads the separators from the ISA and splits segments and elements
│   ├── envelope.py    # ISA/GS/ST envelopes: control numbers, counts, missing trailers
│   ├── claims.py      # 837P loops and claim rules
│   ├── remittance.py  # 835 loops and balancing rules
│   ├── rules.py       # code tables and element rules
│   ├── values.py      # amounts, dates, times, NPI check digit, ICD-10 format
│   ├── validator.py   # runs everything and builds a report
│   ├── report.py      # Issue and Report
│   └── cli.py         # command line
├── samples/
│   ├── valid/         # 4 clean synthetic files (2 claim files, 2 payment files)
│   └── invalid/       # 19 files, each broken in one way
├── tests/             # 272 pytest tests
├── docs/
│   ├── RULES.md
│   ├── TEST_PLAN.md
│   └── TEST_RESULTS.md
└── .github/workflows/tests.yml   # Windows + Linux, Python 3.10 and 3.13
```

## Test approach

- **One test per rule.** Each rule test starts from a clean file and changes a single element, so a failure points at exactly one rule.
- **Boundary values** for dates (leap day `20000229` passes, `19990229` fails, a service date on the file's creation day passes and the next day fails), times (`2359` passes, `2400` fails) and NPIs (the right check digit passes, one off fails).
- **Balancing as a decision table.** Each 835 level (service, claim, payment) is broken on its own, so each failure shows up at only one level.
- **Sample files** give an end-to-end check: every valid sample must pass with no warnings, and every invalid sample must fail with exactly the expected code and nothing else. The sample 835 pays the claim in the sample 837.
- **Mutation check.** Switching off the claim total, NPI, segment count, claim balance and duplicate service line checks was confirmed to make tests fail, so the tests do detect broken rules.

Details: [test plan](docs/TEST_PLAN.md) · [results](docs/TEST_RESULTS.md).

## What I learned

- **An X12 file is envelopes inside envelopes.** ISA/IEA wraps GS/GE, which wraps ST/SE, and each pair has to agree on its control number and counts. One wrong count and the clearinghouse rejects the whole file.
- **The separators aren't fixed.** The ISA segment is fixed width, so the tool reads the `*`, `:` and `~` from it instead of assuming them.
- **An 837P is a tree.** HL segments link the billing provider, subscriber and patient, and each claim has to sit under the right level.
- **Most denials are about details, not format.** A total that doesn't match its lines, a date after the file was made, a diagnosis pointer to nothing, or the same procedure billed twice on one day.
- **An 835 has to balance at three levels:** line, claim and payment. Testing each level on its own taught me how adjustment codes like CO and PR explain the money that wasn't paid.
- **Error or warning is a real decision.** A duplicate line can be a legitimate repeat (modifier 76 or 91), so it's a warning. A claim total that doesn't add up is always an error.
- **My QA habits carried over.** Boundary values on dates, one test per rule, and switching a rule off to prove its tests fail.

## Data

All files are synthetic. Names like `TESTPATIENT, ALEX`, member IDs like `MBR100234`, the
`MAPLE STREET CLINIC` and the `ACME HEALTH PLAN` are made up, tax IDs are placeholder nines,
and phone numbers use the fictional 555 range. NPIs are made-up numbers with a valid check digit.
No real patient data is used.

## Limits

This checks the most important rules from the HIPAA 5010 guides, not every situational rule.
It doesn't check 837I (institutional) or 837D (dental) claims, doesn't look up codes against the
full CPT or ICD-10 code sets, and doesn't send or receive files or build 999/277CA acknowledgments.

## Tech

Python (standard library only) · pytest · pytest-cov · X12 5010 (837P, 835) · GitHub Actions

## License

MIT
