"""Central configuration for the Great Eastern CFF Review POC automation suite.

Every value can be overridden via environment variables or `automation/.env` so
credentials are never hard-coded or committed:

    $env:GE_PASSWORD = "..."
    python automation/run_tests.py --headless
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent        # .../ge-cff-testing/automation
PROJECT = ROOT.parent                         # .../ge-cff-testing

# Auto-load automation/.env if present
_env_file = ROOT / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
del _env_file

_raw_url = os.getenv("GE_BASE_URL", "https://dbl51x63c3s3o.cloudfront.net").rstrip("/")
BASE_URL = _raw_url[:-8] if _raw_url.endswith("/sign-in") else _raw_url
TESTER_NAME = os.getenv("GE_TESTER_NAME", "Alif Najmi")

# Shared fallback password (all demo logins often share one password)
SHARED_PASSWORD = os.getenv("GE_PASSWORD", "")

ACCOUNTS = {
    "Checker": {
        "email": os.getenv("GE_CHECKER_EMAIL", "cff-reviewer@axrail.com"),
        "password": os.getenv("GE_CHECKER_PASSWORD", "") or SHARED_PASSWORD,
        "display": "CFF Checker",
    },
    "Approver": {
        "email": os.getenv("GE_APPROVER_EMAIL", "cff-approver@axrail.com"),
        "password": os.getenv("GE_APPROVER_PASSWORD", "") or SHARED_PASSWORD,
        "display": "CFF Approver",
    },
    "Admin": {
        "email": os.getenv("GE_ADMIN_EMAIL", "cff-admin@axrail.com"),
        "password": os.getenv("GE_ADMIN_PASSWORD", "") or SHARED_PASSWORD,
        "display": "CFF Admin",
    },
}

SCENARIO_FILE = Path(os.getenv(
    "GE_SCENARIO_FILE",
    str(PROJECT / "Internal_Test_Cases_GE_CFF_POC_V1.2.xlsx"),
))
TEST_DATA_DIR = PROJECT / "test-data"
CFF_SAMPLES_DIR = TEST_DATA_DIR / "cff-samples"
CRAFTED_DIR = TEST_DATA_DIR / "crafted"
RESULTS_DIR = Path(os.getenv("GE_RESULTS_DIR")) if os.getenv("GE_RESULTS_DIR") else PROJECT / "results"

# Key source test files
MPOS_FORM_PDF = TEST_DATA_DIR / "MPOS FRMCFF.pdf"
MPOS_QUOTATION_PDF = TEST_DATA_DIR / "MPOS Quotation.pdf"
FPMS_FILE = TEST_DATA_DIR / "FPMSGELCFF0120261201.txt"
CASES_JSON = CFF_SAMPLES_DIR / "cases.json"

# Timeouts (seconds)
UPLOAD_TIMEOUT_SEC = int(os.getenv("GE_UPLOAD_TIMEOUT", "180"))
QUOTATION_TIMEOUT_SEC = int(os.getenv("GE_QUOTATION_TIMEOUT", "120"))
SOW_MAX_MINUTES = 10.0

# Default CFF rules (restored during housekeeping after TC-CR1-04 / TC-CR1-05)
DEFAULT_PI_LIMIT = 30
DEFAULT_FNA_LIMIT = 110
