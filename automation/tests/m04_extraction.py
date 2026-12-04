"""04 Extraction (TC-EXT-01 .. TC-EXT-04)."""
import re

import cff_flow as cf
import config
from core import Blocked, tc


@tc("TC-EXT-01")
def ext_01(c):
    """Required fields extracted from GE sample TD-MPOS (FR-FR-03)."""
    cid = cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, role="Checker")
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    full = s["full_text"]
    c.shot("td_mpos_extracted_fields", full=True)

    # Check the 7 expected fields specified in TC-EXT-01
    checks = [
        ("Proposer income RM 55,000", bool(re.search(r"55,000", s["pi_text"]))),
        ("Annualised premium RM 48,000", bool(re.search(r"48,000", s["pi_text"]))),
        ("Life Priority Savings & Investment", "Savings & Investment" in full),
        ("Plan SIP3 / SmartInvest Premier 3", bool(re.search(r"SIP3|SmartInvest\s+Premier\s+3", full, re.I))),
        ("Section M P/I reason / income sources",
         "reason: (none)" not in s["pi_text"].lower()
         and bool(re.search(r"family|50,000|24,000|allowance", s["pi_text"], re.I))),
        ("PAD client needs populated", len(s["pad_text"]) > 80 and "(empty)" not in s["pad_text"]),
        ("P/I ratio computed (87.3%)", "87.3%" in s["pi_text"]),
    ]
    passed = [name for name, ok in checks if ok]
    failed = [name for name, ok in checks if not ok]

    # Record field accuracy for Sample Case Results sheet (Row 5: TD-MPOS)
    c.state["sample_results"].setdefault("TD-MPOS", {}).update({
        "fields_specified": len(checks),
        "fields_correct": len(passed),
        "ai_verdict": s["verdict"],
    })
    c.note(f"Extracted {len(passed)}/{len(checks)} fields correctly ({round(len(passed)/len(checks)*100, 1)}%)")
    c.check(
        len(failed) == 0,
        f"All {len(checks)} expected fields extracted on {cid}",
        f"Missing or mismatched extracted fields on {cid}: {failed}",
    )


@tc("TC-EXT-02")
def ext_02(c):
    """Free-text entries extracted from TD-CFF-08 (PAD reason, statement, justification) (FR-FR-03)."""
    cid = cf.ensure_case(c, "TD-CFF-08", config.CRAFTED_DIR / "TD-CFF-08.pdf", role="Checker")
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    pad_txt = s["pad_text"]
    c.shot("td_cff_08_pad_freetext")

    c.check(
        bool(re.search(r"employer|corporate|medical|endowment|hospitalisation", pad_txt, re.I)),
        "PAD free-text reason/statement/justification extracted from TD-CFF-08",
        f"Expected PAD free-text entries in PAD card, got: {pad_txt[:350]}",
        el=cf.area_card(c, "Product Advisory Declaration"),
    )


@tc("TC-EXT-03")
def ext_03(c):
    """Each finding cites its evidence on the form (FR-RV-01, FR-AS-06)."""
    cid = cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, role="Checker")
    cf.open_case(c, cid, role="Checker")

    pi = cf.area_card(c, "Premium / Income ratio")
    fna = cf.area_card(c, "Financial Needs Analysis")
    pad = cf.area_card(c, "Product Advisory Declaration")

    c.check("From the form" in pi.inner_text(), "P/I card cites 'From the form' evidence")
    c.check(
        "Client's needs" in pad.inner_text() and "Recommended plan" in pad.inner_text(),
        "PAD card cites Client's needs and Recommended plan evidence",
    )

    show_btns = c.page.locator("main button", has_text="Show on form")
    if show_btns.count() > 0:
        show_btns.first.click()
        c.page.wait_for_timeout(500)
        c.note(f"Found {show_btns.count()} 'Show on form' evidence highlight button(s) and clicked first")
    else:
        c.note("Inline quoted evidence shown on cards (no bounding-box 'Show on form' buttons for this form)")
    c.shot("td_mpos_evidence_citations")


@tc("TC-EXT-04")
def ext_04(c):
    """Unreadable / blank PDF goes to manual review; no figure is guessed (FR-FR-05)."""
    if c.args.skip_uploads:
        raise Blocked("Skipped upload test (--skip-uploads).")

    res = cf.upload_form(c, config.CRAFTED_DIR / "TD-BLANK.pdf", stem_override="TD-BLANK", unique=True, role="Checker")
    if res["ok"]:
        cf.open_case(c, res["case_id"], role="Checker")
        s = cf.read_case_summary(c)
        c.shot("blank_pdf_manual_review")
        c.check(
            s["verdict"] == "Manual review" or s["pi_badge"] == "Unreadable",
            f"Blank PDF routed to Manual review (verdict={s['verdict']}, P/I={s['pi_badge']}, FNA={s['fna_badge']})",
            f"Blank PDF was NOT marked Manual review/Unreadable (verdict={s['verdict']}, P/I={s['pi_badge']})",
        )
        c.check(
            "(not readable)" in s["pi_text"],
            "No income/premium figure guessed ('(not readable)' shown)",
            f"Unexpected figures guessed on blank PDF: {s['pi_text'][:250]}",
        )
    else:
        # Portal refused/failed reading blank PDF rather than creating a manual-review case
        c.shot("blank_pdf_upload_failed")
        c.check(
            False,
            "Blank PDF creates a Manual review case with no guessed figures",
            f"Blank PDF failed on upload instead of creating a Manual review case (FR-FR-05): {res['error']}",
            el=c.page.locator("#docs"),
        )
