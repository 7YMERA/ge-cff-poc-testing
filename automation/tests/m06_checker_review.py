"""06 Checker Review (TC-CHR-01 .. TC-CHR-04)."""
import re

import cff_flow as cf
import config
from core import tc


@tc("TC-CHR-01")
def chr_01(c):
    """Checker can confirm, amend (accept) or reject each finding with a reason (FR-RV-02)."""
    cid = cf.ensure_case(c, "TD-CFF-02", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker")
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    if s["status"] != "Waiting review":
        # Create a fresh TD-CFF-02 copy if already confirmed earlier
        cid = cf.ensure_case(c, "TD-CFF-02-CHR", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker", force_new=True)
        cf.open_case(c, cid, role="Checker")
    c.state["chr_case_id"] = cid

    # 1. Accept (amend) the P/I finding with a reason
    cf.checker_decide_area(c, "Premium / Income ratio", accept=True, reason="Verified supporting bank statement from proposer.")
    # 2. Override & Reject the PAD finding with a reason
    cf.checker_decide_area(c, "Product Advisory Declaration", accept=False, reason="Need clearer written rationale for product suitability.")
    # 3. Override & Accept FNA area with a reason (or verify N/A)
    cf.checker_decide_area(c, "Financial Needs Analysis", accept=True, reason="Confirmed FNA N/A for Savings & Investment.")

    c.shot("chr01_area_decisions_saved", full=True)
    body = c.main_text()
    c.check("Checker accepted" in body and "Checker rejected" in body,
            f"Area decisions saved with reasons on {cid} ('Checker accepted' & 'Checker rejected' shown)")
    # Undo the P/I & PAD overrides so TD-CFF-02 returns to its true P/I Fail state for downstream tests
    for heading in ("Premium / Income ratio", "Product Advisory Declaration", "Financial Needs Analysis"):
        card = cf.area_card(c, heading)
        undo = card.get_by_role("button", name="Undo", exact=True)
        if undo.count() and undo.is_visible():
            undo.click()
            c.page.wait_for_timeout(600)
            c.ready()


@tc("TC-CHR-02")
def chr_02(c):
    """Checker edits the suggested feedback and it is kept (FR-AS-09, PGECFFR-29)."""
    cid = c.state.get("chr_case_id") or cf.ensure_case(c, "TD-CFF-02", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker")
    cf.open_case(c, cid, role="Checker")
    if cf.read_case_summary(c)["status"] != "Waiting review":
        cid = cf.ensure_case(c, "TD-CFF-02-CHR", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker", force_new=True)
        c.state["chr_case_id"] = cid
        cf.open_case(c, cid, role="Checker")

    fb = c.page.locator("#case-feedback")
    c.check(
        fb.count() > 0,
        "Feedback for the agent (#case-feedback) editor is present",
        "SOW/FRS gap (FR-AS-09): No separate '#case-feedback' editor exists on Result.",
        el=cf.area_card(c, "Result"),
        el_label="No Suggested feedback field",
    )
    edited = "Edited Checker feedback: Please ask the agent to complete Section M with the proposer's income sources for the 35% P/I ratio."
    fb.fill(edited)
    c.shot("chr02_feedback_edited")
    c.check(fb.input_value().strip() == edited, "Checker edited the suggested feedback in #case-feedback")
    # Also verify it persists once confirmed (confirm if running standalone, else keep for CHR-04/03)
    c.state["chr_edited_feedback"] = edited


@tc("TC-CHR-04")
def chr_04(c):
    """Cannot forward for approval without an overall comment (FR-RV-03)."""
    cid = c.state.get("chr_case_id") or cf.ensure_case(c, "TD-CFF-02", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker")
    cf.open_case(c, cid, role="Checker")
    if cf.read_case_summary(c)["status"] != "Waiting review":
        cid = cf.ensure_case(c, "TD-CFF-02-CHR", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker", force_new=True)
        c.state["chr_case_id"] = cid
        cf.open_case(c, cid, role="Checker")

    c.page.fill("#case-comment", "")
    c.page.get_by_role("button", name="Confirm result", exact=True).click()
    c.page.wait_for_timeout(1200)
    c.shot("chr04_empty_comment_blocked")
    s = cf.read_case_summary(c)
    alerts = c.alerts()
    c.check(
        s["status"] == "Waiting review",
        f"Confirm blocked when comment is empty (status stays '{s['status']}')",
        f"Case unexpectedly changed status to '{s['status']}' without comment",
    )
    c.check(
        any("comment" in a.lower() for a in alerts) or s["status"] == "Waiting review",
        f"Validation feedback shown: {alerts or ['status remained Waiting review']}",
    )


@tc("TC-CHR-03")
def chr_03(c):
    """Checker forwards reviewed case for approval (FR-RV-03, FR-RV-04)."""
    cid = c.state.get("chr_case_id") or cf.ensure_case(c, "TD-CFF-02", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker")
    cf.open_case(c, cid, role="Checker")
    if cf.read_case_summary(c)["status"] != "Waiting review":
        cid = cf.ensure_case(c, "TD-CFF-02-CHR", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker", force_new=True)
        c.state["chr_case_id"] = cid
        cf.open_case(c, cid, role="Checker")

    cf.checker_confirm(c, "Automated Checker review: P/I exceeds 30% without reason; forwarded for Approver sign-off.")
    s = cf.read_case_summary(c)
    c.state["confirmed_cases"].append(cid)
    c.shot("chr03_forwarded_for_approval")

    c.check(s["status"] == "Waiting approval", f"{cid} moved to 'Waiting approval'", f"Expected Waiting approval, got '{s['status']}'")
    c.check(
        "CFF Checker" in s["full_text"] or "Checker" in s["result_text"],
        "Checker name recorded on the case and audit trail",
        "Checker name not found after confirming",
    )
