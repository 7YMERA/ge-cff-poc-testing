"""07 Approver (TC-APR-01 .. TC-APR-04)."""
import re

import cff_flow as cf
import config
from core import Blocked, tc


def _ensure_waiting_approval(c, preferred_key="TD-CFF-02", src=None, exclude=None):
    """Return a case ID in status 'Waiting approval', confirming a fresh case as Checker if needed."""
    exclude = set(exclude or [])
    # 1) Reuse an un-consumed confirmed case from this run
    for cid in c.state.get("confirmed_cases", []):
        if cid in exclude or cid in c.state.get("approved_cases", []) or cid in c.state.get("rejected_cases", []):
            continue
        cf.open_case(c, cid, role="Approver")
        if cf.read_case_summary(c)["status"] == "Waiting approval":
            return cid

    # 2) Search Master List for any existing Waiting approval case (useful with --skip-uploads)
    cf.goto_master_list(c, role="Approver")
    rows = c.page.locator("main tbody tr").filter(has_text="Waiting approval")
    for i in range(rows.count()):
        m = re.search(r"\b(UPL-\d+|CFF-\d+)\b", rows.nth(i).inner_text())
        if m and m.group(1) not in exclude:
            return m.group(1)

    if c.args.skip_uploads:
        raise Blocked("No 'Waiting approval' case exists and --skip-uploads prevents creating one.")

    # 3) Upload & confirm a fresh case as Checker
    src_path = src or (config.CRAFTED_DIR / f"{preferred_key}.pdf")
    cid = cf.ensure_case(c, f"{preferred_key}-APR", src_path, role="Checker", force_new=True)
    cf.open_case(c, cid, role="Checker")
    cf.checker_confirm(c, f"Confirmed {cid} for Approver workflow testing.")
    c.state["confirmed_cases"].append(cid)
    return cid


@tc("TC-APR-04")
def apr_04(c):
    """Checker cannot approve or reject a Pending Approval case (UC-AUTH-03)."""
    cid = _ensure_waiting_approval(c, preferred_key="TD-CFF-02")
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    c.shot("apr04_checker_on_waiting_approval")

    approve_btn = c.page.get_by_role("button", name="Approve", exact=True)
    reject_btn = c.page.get_by_role("button", name="Reject", exact=True)
    c.check(s["status"] == "Waiting approval", f"Opened Waiting approval case {cid} as Checker")
    c.check(approve_btn.count() == 0, "No Approve button shown to Checker", "Checker unexpectedly sees Approve button")
    c.check(reject_btn.count() == 0, "No Reject button shown to Checker", "Checker unexpectedly sees Reject button")


@tc("TC-APR-03")
def apr_03(c):
    """No route back (return / send back) to the Checker (FR-AP-02, SOW assumption 17)."""
    cid = _ensure_waiting_approval(c, preferred_key="TD-CFF-02")
    cf.open_case(c, cid, role="Approver")
    c.shot("apr03_no_return_action")

    return_btns = c.page.locator("main button").filter(has_text=re.compile(r"return|send\s*back|rework", re.I))
    c.check(
        return_btns.count() == 0,
        f"No Return / Send back button shown on Waiting approval case {cid} (sequential flow)",
        f"Found unexpected return button(s): {return_btns.all_inner_texts()}",
    )
    c.check(
        c.page.get_by_role("button", name="Approve", exact=True).count() > 0
        and c.page.get_by_role("button", name="Reject", exact=True).count() > 0,
        "Only Approve and Reject actions are offered to the Approver",
    )


@tc("TC-APR-01")
def apr_01(c):
    """Approver corrects a finding/feedback with a reason and approves (FR-AP-04, FR-AP-03, PGECFFR-30)."""
    cid = _ensure_waiting_approval(c, preferred_key="TD-CFF-03")
    cf.open_case(c, cid, role="Approver")

    fix_fb = c.page.locator("#fix-feedback")
    fix_why = c.page.locator("#fix-why")
    save_corr = c.page.get_by_role("button", name="Save correction", exact=True)
    has_fix = fix_fb.count() > 0 and fix_why.count() > 0 and save_corr.count() > 0

    if has_fix:
        # 1. Amend a finding decision as Approver
        cf.checker_decide_area(c, "Premium / Income ratio", accept=True, reason="Approver verified P/I supporting evidence.")
        # 2. Amend feedback & save correction with reason
        fix_fb.fill("Approver updated feedback: P/I supporting documents verified and accepted.")
        fix_why.fill("Clarified agent feedback before approval.")
        save_corr.click()
        c.page.locator("ul[aria-label='Approver corrections']").wait_for(state="visible", timeout=15000)
        c.ready()
        c.shot("apr01_approver_correction_saved")

    # Approve the case regardless so downstream Review Record & Admin tests have an Approved case
    cf.approver_approve(c)
    c.state["approved_cases"].append(cid)
    s = cf.read_case_summary(c)
    c.shot("apr01_approver_approved")

    c.check(s["status"] == "Approved", f"{cid} moved to status Approved", f"Expected Approved, got '{s['status']}'")
    c.check("Approver" in s["full_text"], "Approver name/action recorded in audit trail")
    c.check(
        has_fix,
        "Approver amended finding and feedback with reason before approving (FR-AP-04)",
        f"Case {cid} was approved (FR-AP-03), BUT SOW/FRS gap (FR-AP-04): Approver has no edit/correction controls before approving.",
        el=cf.area_card(c, "Result"),
        el_label="Approver approved, but no finding/feedback edit controls (FR-AP-04)",
    )
    c.check(
        "Corrected by" in s["result_text"],
        "Approver correction history recorded with name and reason on Result card",
        "No 'Corrected by' entry shown after Approver saved correction",
    )


@tc("TC-APR-02")
def apr_02(c):
    """Approver rejects with a reason; case is closed and not sent back to Checker (FR-AP-02)."""
    cid = _ensure_waiting_approval(c, preferred_key="TD-CFF-09", exclude=c.state.get("approved_cases"))
    cf.open_case(c, cid, role="Approver")

    # Verify empty reject reason is blocked
    c.page.fill("#reject-reason", "")
    c.page.get_by_role("button", name="Reject", exact=True).click()
    c.page.wait_for_timeout(800)
    c.check(cf.read_case_summary(c)["status"] == "Waiting approval", "Reject without reason is blocked")

    reason = "Automated Approver rejection: missing client signature evidence on section M."
    cf.approver_reject(c, reason)
    c.state["rejected_cases"].append(cid)
    s = cf.read_case_summary(c)
    c.shot("apr02_approver_rejected")

    c.check(s["status"] == "Rejected", f"{cid} moved to status Rejected", f"Expected Rejected, got '{s['status']}'")
    c.check(reason in s["result_text"], "Rejection reason is displayed on the case")

    # Verify the rejected case is closed for the Checker (no Confirm or edit controls)
    cf.open_case(c, cid, role="Checker")
    c.check(
        c.page.get_by_role("button", name="Confirm result", exact=True).count() == 0,
        f"Rejected case {cid} is closed (Checker cannot re-edit or re-confirm)",
        f"Rejected case {cid} unexpectedly still shows Confirm result to Checker",
    )
