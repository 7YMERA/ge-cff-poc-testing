# Great Eastern CFF Review POC — Automated Test Suite

Playwright (Python) end-to-end test suite for the Great Eastern Customer Fact Find (CFF) Review POC portal (`https://dbl51x63c3s3o.cloudfront.net`), modeled on `denis-asia-testing` and aligned with `Internal_Test_Cases_GE_CFF_POC_V1.2.xlsx` (FRS V1.0 rev. 3 Dec 2026, SOW POC-MY-26028 + CR #1 & CR #2 — **56 scenarios across 12 modules**).

## Layout

| Path | Description |
|---|---|
| `Internal_Test_Cases_GE_CFF_POC_V1.2.xlsx` | Local template copy of the V1.2 workbook (all live formulas preserved). |
| `automation/config.py` | Environment-driven configuration (auto-loads `automation/.env`). |
| `automation/core.py` | Multi-role Playwright context (`Checker`, `Approver`, `Admin`), red-box / green-banner PASS/FAIL/BLOCKED evidence capture, runner. |
| `automation/cff_flow.py` | Reusable portal flows (unique run-stamped uploads, case summary parser, area overrides, confirm/approve/reject, FPMS panel, review rules, quotation cross-check). |
| `automation/prepare_test_data.py` | Generates crafted test data files (`TD-CFF-01..10.pdf`, `TD-CFF-01.quotation.pdf`, `CFF-2004-blank-benefit.quotation.pdf`, PNG/JPG/TIFF images, blank PDF, `.docx`, `.csv`, `.xlsx`). |
| `automation/report.py` | Writes a timestamped copy of the V1.2 workbook (module sheets, `Issue Register`, `Run Log`, `Sample Case Results`, evidence hyperlinks, `Evidence Gallery`) plus an `ANALYSIS_REPORT.md` executive breakdown. |
| `automation/run_tests.py` | CLI runner for all 56 scenarios. |
| `automation/tests/m01_*.py .. m12_*.py` | All 12 test modules (`TC-LOG-01` through `TC-E2E-03`). |
| `test-data/` | Local copies of `MPOS FRMCFF.pdf`, `MPOS Quotation.pdf`, `FPMSGELCFF0120261201.txt`, `cff-samples/` (`CFF-2001..2008`), and `crafted/`. |
| `results/` | Timestamped run folders (`results.json`, `evidence/*.png`, `downloads/`, `Test_Result_GE_CFF_POC_*.xlsx`). |

## Setup

```powershell
cd C:\Users\eagle\Dev\ge-cff-testing
pip install -r automation\requirements.txt
playwright install chromium
```

Configure credentials (never commit `automation/.env`):

```powershell
Copy-Item automation\.env.example automation\.env
# Edit automation\.env and set GE_PASSWORD (or role-specific passwords)
```

Or pass via PowerShell environment variable for the session:

```powershell
$env:GE_PASSWORD = "<demo-password>"
```

## Running Tests

```powershell
# 1. List all 56 scenarios and verify registration
python automation\run_tests.py --list

# 2. Run the full 56-scenario suite (visible browser)
python automation\run_tests.py

# 3. Run headless at full speed
python automation\run_tests.py --headless --slow-mo 0

# 4. Run specific scenarios or modules
python automation\run_tests.py --only TC-LOG TC-CR1 --headless
python automation\run_tests.py --module "05 AI Review" "11 CR2" --headless

# 5. Read-only / no new Bedrock uploads (reuses existing Master List cases)
python automation\run_tests.py --skip-uploads --only TC-LOG TC-LST TC-ADM TC-CR1

# 6. Run against local Vite mock mode (no AWS password required)
# (start `make web-dev` in C:\Users\eagle\Dev\ge-poc first)
python automation\run_tests.py --mock --base-url http://localhost:5173 --only TC-LOG-01 TC-CR1
```

## Notes

- **Unique upload filenames**: The portal rejects duplicate form names across all users. `cff_flow.py` automatically stages each upload with a per-run suffix (`_<run_tag>`) so re-runs never collide, and caches `case_id`s within a run so each form is only read by Bedrock once.
- **CR #1 housekeeping**: `TC-CR1-04`, `TC-CR1-05`, and the top-level `finally:` block automatically restore the Review Rules back to **P/I = 30%** and **FNA = 110%**.
- **SOW / FRS gap detection**: Per the V1.2 workbook rule (*"A behaviour the SOW / FRS requires that the portal does not do is a Fail: log it in the Issue Register"*), scenarios covering unimplemented FRS items (e.g. Forgot password, Excel Master Listing upload, TIFF/CSV formats, Master List text search, AI Suggested Feedback, Approver finding edit, per-case verdict download) execute honestly, fail with an annotated screenshot, and auto-populate the `Issue Register`.
