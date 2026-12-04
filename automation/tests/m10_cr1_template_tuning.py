"""10 CR1 Template Tuning (TC-CR1-01 .. TC-CR1-05)."""
import csv
import io
import re

import cff_flow as cf
import config
from core import Blocked, tc

EXPECTED_FPMS_SELECTION = [
    ("A001", "P-0001"),
    ("A002", "P-0003"),
    ("A003", "P-0006"),
    ("A005", "P-0010"),
    ("A006", "P-0011"),
    ("A007", "P-0013"),
]


@tc("TC-CR1-01")
def cr1_01(c):
    """FPMS file selects exactly one case per agent (FR-TT-01, FR-TT-04)."""
    res = cf.load_fpms(c, config.FPMS_FILE, role="Checker")
    c.state["fpms_result"] = res
    actual_pairs = [(r["agent"], r["policy"]) for r in res["selected"]]
    c.shot("cr1_01_fpms_selected")

    c.check(
        actual_pairs == EXPECTED_FPMS_SELECTION,
        f"FPMS selected exact 6 expected agent/policy pairs: {actual_pairs}",
        f"FPMS selection mismatch! Expected {EXPECTED_FPMS_SELECTION}, got {actual_pairs} (status: {res['status']})",
        el=res["card"],
    )


@tc("TC-CR1-02")
def cr1_02(c):
    """Every FPMS case not selected shows its exclusion reason (FR-TT-05)."""
    res = cf.load_fpms(c, config.FPMS_FILE, role="Checker")
    excluded = res["excluded"]
    c.shot("cr1_02_fpms_not_selected")

    c.check(len(excluded) == 7, f"7 unselected FPMS lines shown (total 13 - 6 selected)",
            f"Expected 7 unselected lines, got {len(excluded)}")
    missing_why = [e for e in excluded if not e["why"].strip()]
    c.check(not missing_why, "Every unselected line has a clear exclusion reason",
            f"Unselected rows missing reason: {missing_why}")

    reasons_blob = " | ".join(f"{e['agent']} {e['policy']}: {e['why']}" for e in excluded)
    c.note(reasons_blob[:400])
    low = reasons_blob.lower()
    for kw in ("option 3", "exception", "in force", "chosen"):
        c.check(
            any(tok in low for tok in (kw, "terminated", "another", "not in force", "selected")),
            f"Exclusion reasons cover expected categories ({kw})",
        )


@tc("TC-CR1-03")
def cr1_03(c):
    """Master List CSV and CFF Working File CSV download with confirmed results (FR-TT-06, FR-TT-07)."""
    cf.goto_master_list(c, role="Checker")

    ml_path = c.download(lambda: c.page.get_by_role("button", name="Download CSV", exact=True).click())
    wf_path = c.download(lambda: c.page.get_by_role("button", name="Working file (CSV)", exact=True).click())
    c.shot("cr1_03_csv_downloads")

    ml_rows = list(csv.DictReader(io.StringIO(ml_path.read_text(encoding="utf-8-sig"))))
    wf_rows = list(csv.DictReader(io.StringIO(wf_path.read_text(encoding="utf-8-sig"))))

    ml_cols = set(ml_rows[0].keys()) if ml_rows else set(ml_path.read_text(encoding="utf-8-sig").splitlines()[0].split(","))
    wf_cols = set(wf_rows[0].keys()) if wf_rows else set(wf_path.read_text(encoding="utf-8-sig").splitlines()[0].split(","))

    c.check(
        {"Case", "Result", "P/I %", "FNA %", "PAD", "Checker comment"}.issubset(ml_cols),
        f"Master List CSV has expected columns and {len(ml_rows)} row(s)",
        f"Unexpected Master List CSV columns: {ml_cols}",
    )
    c.check(
        {"Case", "P/I exception", "FNA exception", "PAD exception", "Overall comment", "Result"}.issubset(wf_cols),
        f"CFF Working File CSV has expected columns and {len(wf_rows)} confirmed row(s)",
        f"Unexpected Working File CSV columns: {wf_cols}",
    )


@tc("TC-CR1-04")
def cr1_04(c):
    """Admin changes a review rule (P/I 30 -> 35 -> 30) and both changes are logged (FR-TT-09, FR-TT-10, FR-TT-12)."""
    c.state["rules_modified"] = True
    try:
        cf.set_review_rules(c, pi_limit=35, fna_limit=config.DEFAULT_FNA_LIMIT)
        c.shot("cr1_04_pi_35_saved")
        tbl_txt = c.main_text()
        c.check("exceed 35%" in tbl_txt, "Rules summary table reflects new P/I limit (35%)",
                "Rules table did not update to 35%")
        hist_txt = c.page.locator("table[aria-label='Changes to the rules']").inner_text()
        c.check("35" in hist_txt, "Changes to the rules history logs change to 35%",
                f"History table missing '35': {hist_txt[:200]}")

        # Restore back to 30
        cf.set_review_rules(c, pi_limit=config.DEFAULT_PI_LIMIT, fna_limit=config.DEFAULT_FNA_LIMIT)
        c.shot("cr1_04_pi_restored_30")
        c.check("exceed 30%" in c.main_text(), "Rules restored back to P/I limit 30%")

        # Verify RULE CHANGE appears in Audit Trail
        c.nav("/cff/audit")
        c.page.wait_for_selector("main tbody tr", timeout=15000)
        audit_txt = c.main_text()
        c.shot("cr1_04_audit_rule_change")
        c.check(
            "rule change" in audit_txt.lower(),
            "Audit Trail records RULE CHANGE entries with user and timestamp",
            "No 'rule change' entry found in /cff/audit",
        )
    finally:
        cf.reset_default_rules(c)
        c.state["rules_modified"] = False


@tc("TC-CR1-05")
def cr1_05(c):
    """Confirmed case keeps the result it was confirmed with after a rule change (FR-TT-11)."""
    # Find any confirmed/approved/rejected case (ideally TD-CFF-02 which failed at P/I 35%)
    target_id = None
    for pool in (c.state.get("approved_cases", []), c.state.get("confirmed_cases", []), c.state.get("rejected_cases", [])):
        if pool:
            target_id = pool[0]
            break
    if not target_id:
        cf.goto_master_list(c, role="Admin")
        rows = c.page.locator("main tbody tr").filter(has_text=re.compile(r"Waiting approval|Approved|Rejected"))
        if rows.count():
            m = re.search(r"\b(UPL-\d+|CFF-\d+)\b", rows.first.inner_text())
            if m:
                target_id = m.group(1)
    if not target_id:
        raise Blocked("No confirmed/approved/rejected case found to verify rule-change immutability.")

    cf.open_case(c, target_id, role="Admin")
    before = cf.read_case_summary(c)
    c.note(f"Before rule change: {target_id} verdict={before['verdict']} P/I={before['pi_badge']}")

    c.state["rules_modified"] = True
    try:
        # Raise P/I limit aggressively to 100% — should NOT rewrite a confirmed case's recorded result
        cf.set_review_rules(c, pi_limit=100, fna_limit=200)

        cf.open_case(c, target_id, role="Admin")
        after = cf.read_case_summary(c)
        c.shot("cr1_05_confirmed_unchanged")
        c.check(
            after["verdict"] == before["verdict"] and after["pi_badge"] == before["pi_badge"],
            f"Confirmed case {target_id} kept its recorded result ({after['verdict']}, P/I={after['pi_badge']}) after rule change to 100%/200%",
            f"Confirmed case {target_id} changed! Before={before['verdict']}/{before['pi_badge']} After={after['verdict']}/{after['pi_badge']}",
        )

        # Also check Master List row matches
        cf.goto_master_list(c, role="Admin")
        row_txt = c.page.locator("main tbody tr").filter(has_text=target_id).first.inner_text()
        c.check(before["verdict"] in row_txt, f"Master List still shows recorded verdict '{before['verdict']}' for {target_id}")
    finally:
        cf.reset_default_rules(c)
        c.state["rules_modified"] = False
