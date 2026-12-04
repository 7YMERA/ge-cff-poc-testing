"""11 CR2 Quotation Check (TC-CR2-01 .. TC-CR2-05)."""
import cff_flow as cf
import config
from core import Blocked, tc


def _ensure_drafted_for_quote(c, key, form_path):
    """Return a drafted case ID for quotation cross-check (only drafted cases allow uploading a quotation)."""
    cid = cf.ensure_case(c, key, form_path, role="Checker")
    cf.open_case(c, cid, role="Checker")
    if cf.read_case_summary(c)["status"] != "Waiting review":
        if c.args.skip_uploads:
            raise Blocked(f"Case {cid} ({key}) is no longer drafted and --skip-uploads prevents uploading a fresh copy.")
        cid = cf.ensure_case(c, f"{key}-Q", form_path, role="Checker", force_new=True)
    return cid


@tc("TC-CR2-01")
def cr2_01(c):
    """GE sample TD-MPOS: premium Match (48,000), plan Match (SIP3), sum assured Not applicable (FR-QC-02..05)."""
    cid = _ensure_drafted_for_quote(c, "TD-MPOS", config.MPOS_FORM_PDF)
    s = cf.upload_quotation(c, cid, config.MPOS_QUOTATION_PDF)
    q = s["quotation_rows"]
    c.shot("cr2_01_mpos_quotation_match")

    c.check(bool(q), f"Quotation cross-check table rendered on {cid}", "Quotation cross-check table did not appear")
    prem = q.get("Annualised premium", {})
    plan = q.get("Plan", {})
    sa = q.get("Sum assured", {})
    c.check(prem.get("result") == "Match", f"Annualised premium: Match ({prem.get('form')} vs {prem.get('quotation')})",
            f"Expected Premium Match, got {prem}")
    c.check(plan.get("result") == "Match", f"Plan: Match ({plan.get('form')} vs {plan.get('quotation')})",
            f"Expected Plan Match, got {plan}")
    c.check(sa.get("result") == "Not applicable", f"Sum assured: Not applicable (Savings & Investment)",
            f"Expected Sum assured Not applicable, got {sa}")


@tc("TC-CR2-02")
def cr2_02(c):
    """CFF-2002: Annualised premium mismatch finding with both values and sources (FR-QC-03, FR-QC-07, FR-QC-09)."""
    cid = _ensure_drafted_for_quote(c, "CFF-2002", config.CFF_SAMPLES_DIR / "CFF-2002.form.pdf")
    s = cf.upload_quotation(c, cid, config.CFF_SAMPLES_DIR / "CFF-2002.quotation.pdf")
    q = s["quotation_rows"]
    c.shot("cr2_02_premium_mismatch")

    prem = q.get("Annualised premium", {})
    c.check(prem.get("result") == "Mismatch", f"Premium Mismatch detected ({prem.get('form')} vs {prem.get('quotation')})",
            f"Expected Annualised premium Mismatch on {cid}, got {prem}")
    c.check("Findings for the checker" in s["full_text"], "Mismatch listed under 'Findings for the checker'")


@tc("TC-CR2-03")
def cr2_03(c):
    """CFF-2005: Plan mismatch finding (FR-QC-04, FR-QC-09)."""
    cid = _ensure_drafted_for_quote(c, "CFF-2005", config.CFF_SAMPLES_DIR / "CFF-2005.form.pdf")
    s = cf.upload_quotation(c, cid, config.CFF_SAMPLES_DIR / "CFF-2005.quotation.pdf")
    q = s["quotation_rows"]
    c.shot("cr2_03_plan_mismatch")

    plan = q.get("Plan", {})
    c.check(plan.get("result") == "Mismatch", f"Plan Mismatch detected ({plan.get('form')} vs {plan.get('quotation')})",
            f"Expected Plan Mismatch on {cid}, got {plan}")
    c.check("Findings for the checker" in s["full_text"], "Plan mismatch listed under 'Findings for the checker'")


@tc("TC-CR2-04")
def cr2_04(c):
    """CFF-2003: Sum assured above 110% of FNA shortfall -> Mismatch finding (FR-QC-05)."""
    cid = _ensure_drafted_for_quote(c, "CFF-2003", config.CFF_SAMPLES_DIR / "CFF-2003.form.pdf")
    s = cf.upload_quotation(c, cid, config.CFF_SAMPLES_DIR / "CFF-2003.quotation.pdf")
    q = s["quotation_rows"]
    c.shot("cr2_04_sum_assured_mismatch")

    sa = q.get("Sum assured", {})
    c.check(sa.get("result") == "Mismatch",
            f"Sum assured Mismatch detected ({sa.get('form')} vs {sa.get('quotation')})",
            f"Expected Sum assured Mismatch (500,000 > 110% of 400,000) on {cid}, got {sa}")
    c.check("Findings for the checker" in s["full_text"], "Sum assured mismatch listed under 'Findings for the checker'")


@tc("TC-CR2-05")
def cr2_05(c):
    """CFF-2004 with benefit amount blanked -> Sum assured 'Not computable' finding, never a pass (FR-QC-06)."""
    cid = _ensure_drafted_for_quote(c, "CFF-2004", config.CFF_SAMPLES_DIR / "CFF-2004.form.pdf")
    blank_q = config.CRAFTED_DIR / "CFF-2004-blank-benefit.quotation.pdf"
    s = cf.upload_quotation(c, cid, blank_q)
    q = s["quotation_rows"]
    c.shot("cr2_05_sum_assured_not_computable")

    sa = q.get("Sum assured", {})
    c.check(sa.get("result") == "Not computable",
            f"Sum assured reported as 'Not computable' (never a pass) on {cid}",
            f"Expected Sum assured 'Not computable' on {cid}, got {sa}")
    c.check("Findings for the checker" in s["full_text"], "Not computable listed under 'Findings for the checker'")
