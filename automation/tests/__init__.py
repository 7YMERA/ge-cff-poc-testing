"""Import every CFF test module so @tc decorators register all 56 scenarios."""
from . import (  # noqa: F401
    m01_login,
    m02_upload,
    m03_case_list,
    m04_extraction,
    m05_ai_checks,
    m06_checker_review,
    m07_approver,
    m08_admin_readonly,
    m09_review_record,
    m10_cr1_template_tuning,
    m11_cr2_quotation_check,
    m12_end_to_end,
)
