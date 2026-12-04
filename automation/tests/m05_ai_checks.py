"""05 AI Review Checks (TC-CHK-01 .. TC-CHK-13)."""
import re

import cff_flow as cf
import config
from core import tc


def _open_td(c, key, src=None):
    src_path = src or (config.CRAFTED_DIR / f"{key}.pdf")
    cid = cf.ensure_case(c, key, src_path, role="Checker")
    cf.open_case(c, cid, role="Checker")
    return cid, cf.read_case_summary(c)


@tc("TC-CHK-01")
def chk_01(c):
    """P/I within 30% (boundary: exactly 30.0%) -> OK (FR-AS-01, FR-AS-07)."""
    cid, s = _open_td(c, "TD-CFF-09")
    c.shot("chk01_pi_30pct")
    c.check("30.0%" in s["pi_text"] or "30%" in s["pi_text"], f"{cid}: P/I shows 30.0%", f"P/I text: {s['pi_text'][:200]}")
    c.check(s["pi_badge"] == "OK", f"{cid}: P/I badge is OK", f"Expected P/I OK, got '{s['pi_badge']}'")


@tc("TC-CHK-02")
def chk_02(c):
    """P/I above 30% with a reason (TD-MPOS: 87.3%, RM48,000 / RM55,000) -> OK (FR-AS-01, FR-AS-03)."""
    cid, s = _open_td(c, "TD-MPOS", config.MPOS_FORM_PDF)
    c.shot("chk02_mpos_pi_with_reason")
    c.check("87.3%" in s["pi_text"], f"{cid}: P/I computed as 87.3% (RM48,000 / RM55,000)", f"P/I text: {s['pi_text'][:220]}")
    c.check(s["pi_badge"] == "OK", f"{cid}: P/I is OK (Section M reason accepted)", f"Expected P/I OK, got '{s['pi_badge']}'")


@tc("TC-CHK-03")
def chk_03(c):
    """P/I above 30% without a reason (TD-CFF-02: 35%) -> Not OK, Verdict Fail (FR-AS-01, FR-AS-03, FR-AS-07)."""
    cid, s = _open_td(c, "TD-CFF-02")
    c.shot("chk03_pi_35pct_no_reason")
    c.check("35.0%" in s["pi_text"] or "35%" in s["pi_text"], f"{cid}: P/I shows 35.0%", f"P/I text: {s['pi_text'][:200]}")
    c.check(s["pi_badge"] == "Not OK", f"{cid}: P/I badge is Not OK", f"Expected P/I Not OK, got '{s['pi_badge']}'")
    c.check(s["verdict"] == "Fail", f"{cid}: Overall verdict is Fail", f"Expected Fail, got '{s['verdict']}'")


@tc("TC-CHK-04")
def chk_04(c):
    """P/I reason 'Others' with empty text (TD-CFF-04: 40%) -> Not OK, Verdict Fail (FR-AS-03)."""
    cid, s = _open_td(c, "TD-CFF-04")
    c.shot("chk04_pi_others_empty")
    c.check("40.0%" in s["pi_text"] or "40%" in s["pi_text"], f"{cid}: P/I shows 40.0%", f"P/I text: {s['pi_text'][:200]}")
    c.check(s["pi_badge"] == "Not OK", f"{cid}: P/I badge is Not OK ('Others' without text)", f"Expected P/I Not OK, got '{s['pi_badge']}'")
    c.check(s["verdict"] == "Fail", f"{cid}: Overall verdict is Fail", f"Expected Fail, got '{s['verdict']}'")


@tc("TC-CHK-05")
def chk_05(c):
    """FNA within 110% (TD-CFF-01: Medical / HealthCare, FNA 100%) -> OK (FR-AS-02)."""
    cid, s = _open_td(c, "TD-CFF-01")
    c.shot("chk05_fna_100pct")
    c.check("100.0%" in s["fna_text"] or "100%" in s["fna_text"], f"{cid}: FNA shows 100%", f"FNA text: {s['fna_text'][:200]}")
    c.check(s["fna_badge"] == "OK", f"{cid}: FNA badge is OK", f"Expected FNA OK, got '{s['fna_badge']}'")


@tc("TC-CHK-06")
def chk_06(c):
    """FNA above 110% with a reason (TD-CFF-06: Legacy Planning, FNA 120%) -> OK (FR-AS-02, FR-AS-03)."""
    cid, s = _open_td(c, "TD-CFF-06")
    c.shot("chk06_fna_120pct_with_reason")
    c.check("120.0%" in s["fna_text"] or "120%" in s["fna_text"], f"{cid}: FNA shows 120%", f"FNA text: {s['fna_text'][:200]}")
    c.check(s["fna_badge"] == "OK", f"{cid}: FNA badge is OK (reason given)", f"Expected FNA OK, got '{s['fna_badge']}'")


@tc("TC-CHK-07")
def chk_07(c):
    """FNA above 110% without a reason (TD-CFF-05: Debt Cancellation, FNA 120%) -> Not OK, Fail (FR-AS-02, FR-AS-07)."""
    cid, s = _open_td(c, "TD-CFF-05")
    c.shot("chk07_fna_120pct_no_reason")
    c.check("120.0%" in s["fna_text"] or "120%" in s["fna_text"], f"{cid}: FNA shows 120%", f"FNA text: {s['fna_text'][:200]}")
    c.check(s["fna_badge"] == "Not OK", f"{cid}: FNA badge is Not OK", f"Expected FNA Not OK, got '{s['fna_badge']}'")
    c.check(s["verdict"] == "Fail", f"{cid}: Overall verdict is Fail", f"Expected Fail, got '{s['verdict']}'")


@tc("TC-CHK-08")
def chk_08(c):
    """FNA not applicable for Savings & Investment (TD-MPOS) -> N/A (FR-AS-02)."""
    cid, s = _open_td(c, "TD-MPOS", config.MPOS_FORM_PDF)
    c.shot("chk08_fna_na")
    c.check(s["fna_badge"] == "N/A", f"{cid}: FNA badge is N/A for Savings & Investment", f"Expected FNA N/A, got '{s['fna_badge']}'")


@tc("TC-CHK-09")
def chk_09(c):
    """PAD: plan matches the need (TD-MPOS: SIP3 meets Savings & Investment) -> OK (FR-AS-05)."""
    cid, s = _open_td(c, "TD-MPOS", config.MPOS_FORM_PDF)
    c.shot("chk09_pad_match")
    c.check(s["pad_badge"] == "OK", f"{cid}: PAD badge is OK", f"Expected PAD OK, got '{s['pad_badge']}'")
    c.check(
        bool(re.search(r"SIP3|SmartInvest|Savings", s["pad_text"], re.I)),
        "PAD finding quotes the Record of Advice / recommended plan",
        f"PAD card text did not reference SIP3/Savings: {s['pad_text'][:250]}",
    )


@tc("TC-CHK-10")
def chk_10(c):
    """PAD: mismatch with reason, statement and justification (TD-CFF-08) -> OK (FR-AS-04, FR-AS-05)."""
    cid, s = _open_td(c, "TD-CFF-08")
    c.shot("chk10_pad_mismatch_justified")
    c.check("Does not match" in s["pad_text"], f"{cid}: AI detected plan/need mismatch", f"PAD text: {s['pad_text'][:250]}")
    c.check(s["pad_badge"] == "OK", f"{cid}: PAD badge is OK (mismatch justified with reason, statement, justification)",
            f"Expected PAD OK on justified mismatch, got '{s['pad_badge']}'")


@tc("TC-CHK-11")
def chk_11(c):
    """PAD: mismatch without justification (TD-CFF-07) -> Not OK, missing parts named, Fail (FR-AS-05, FR-AS-07)."""
    cid, s = _open_td(c, "TD-CFF-07")
    c.shot("chk11_pad_mismatch_unjustified")
    c.check(s["pad_badge"] == "Not OK", f"{cid}: PAD badge is Not OK", f"Expected PAD Not OK, got '{s['pad_badge']}'")
    c.check(
        bool(re.search(r"Missing:|reason|statement|justification", s["pad_text"], re.I)),
        "PAD finding names the missing parts",
        f"Missing parts not named in PAD card: {s['pad_text'][:250]}",
    )
    c.check(s["verdict"] == "Fail", f"{cid}: Overall verdict is Fail", f"Expected Fail, got '{s['verdict']}'")


@tc("TC-CHK-12")
def chk_12(c):
    """All three areas (P/I, FNA, PAD) Not OK -> Verdict Fail (TD-CFF-10) (FR-AS-07, UC-ASM-04)."""
    cid, s = _open_td(c, "TD-CFF-10")
    c.shot("chk12_all_three_fail", full=True)
    c.check(s["pi_badge"] == "Not OK", f"{cid}: P/I is Not OK", f"Got P/I='{s['pi_badge']}'")
    c.check(s["fna_badge"] == "Not OK", f"{cid}: FNA is Not OK", f"Got FNA='{s['fna_badge']}'")
    c.check(s["pad_badge"] == "Not OK", f"{cid}: PAD is Not OK", f"Got PAD='{s['pad_badge']}'")
    c.check(s["verdict"] == "Fail", f"{cid}: Overall verdict is Fail", f"Got verdict='{s['verdict']}'")


@tc("TC-CHK-13")
def chk_13(c):
    """Suggested feedback drafted for the agent (TD-CFF-02) (FR-AS-09, PGECFFR-29)."""
    cid, s = _open_td(c, "TD-CFF-02")
    res_card = cf.area_card(c, "Result")
    fb = c.page.locator("#case-feedback")
    fb_val = fb.input_value().strip() if fb.count() else ""
    c.shot("chk13_suggested_feedback")
    c.check(
        fb.count() > 0 and bool(fb_val),
        f"Suggested agent feedback drafted on {cid}: {fb_val[:140]}",
        "SOW/FRS gap (FR-AS-09): No AI/rule-drafted 'Feedback for the agent' (#case-feedback) is populated on the Case page.",
        el=res_card,
        el_label="No Suggested Feedback drafted for agent",
    )
    c.check(
        bool(re.search(r"P/I|premium|30%|reason", fb_val, re.I)),
        "Drafted feedback reflects the P/I finding",
        f"Drafted feedback did not mention P/I issue: {fb_val[:200]}",
        el=fb,
    )
