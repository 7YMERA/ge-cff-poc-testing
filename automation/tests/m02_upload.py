"""02 Upload (TC-UPL-01 .. TC-UPL-07)."""
import re

import cff_flow as cf
import config
from core import Blocked, tc


@tc("TC-UPL-01")
def upl_01(c):
    """Upload the Master Listing (Excel) — FR-DL-01, FR-DL-02 (PGECFFR-32)."""
    cf.goto_master_list(c, role="Checker")
    ml_btn = c.page.get_by_role("button", name="Master Listing", exact=True)
    if ml_btn.count() == 0:
        panel = cf.open_add_forms(c)
        c.check(
            False,
            "Master Listing Excel upload button available",
            "SOW/FRS gap (FR-DL-01, FR-DL-02): No 'Master Listing' Excel upload button exists on Master List.",
            el=panel,
            el_label="No Master Listing Excel upload",
        )
    if ml_btn.get_attribute("aria-expanded") != "true":
        ml_btn.click()
    card = c.page.locator("main [data-slot='card']").filter(has_text="Add the Master Listing").first
    card.wait_for(state="visible", timeout=10000)

    xlsx_path = cf.stage_file(c, config.CRAFTED_DIR / "TD-MASTER-LISTING.xlsx", stem_override="TD-MASTER-LISTING", unique=True)
    card.locator("input[type='file']").first.set_input_files(str(xlsx_path))
    status_el = card.locator("p[role='status']").first
    status_el.wait_for(state="visible", timeout=20000)
    status_txt = status_el.inner_text().strip()
    c.ready()
    c.shot("master_listing_uploaded")

    c.check(
        "cases added" in status_txt or "already listed" in status_txt,
        f"Master Listing Excel uploaded: {status_txt}",
        f"Unexpected Master Listing status: {status_txt}",
        el=card,
    )
    # Verify Missing Form filter & POL-P-ML001 row
    mf_chip = c.page.locator("[aria-label='Filter cases'] button").filter(has_text=re.compile(r"^Missing Form\b")).first
    c.check(mf_chip.count() > 0, "Missing Form filter chip present on Master List")
    mf_chip.click()
    c.page.wait_for_timeout(400)
    c.shot("master_listing_missing_form_rows")
    body = c.main_text()
    c.check("Missing Form" in body and ("P-ML001" in body or "POL-" in body),
            "Listed cases without a CFF form appear with status 'Missing Form'")


@tc("TC-UPL-02")
def upl_02(c):
    """Upload a CFF form (PDF) — GE sample MPOS FRMCFF.pdf (TD-MPOS)."""
    if c.args.skip_uploads:
        cid = cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, match_hints=["MPOS", "Testing"])
        cf.open_case(c, cid, role="Checker")
        summary = cf.read_case_summary(c)
        c.check(bool(summary["verdict"]), f"Reused {cid}: status={summary['status']}, verdict={summary['verdict']}")
        return

    res = cf.upload_form(c, config.MPOS_FORM_PDF, stem_override="TD-MPOS", unique=True, role="Checker")
    c.check(res["ok"], f"MPOS FRMCFF.pdf processed -> {res['case_id']} in {res['elapsed_sec']}s",
            f"Upload of MPOS FRMCFF.pdf failed: {res['error']}")

    c.state["cases"]["TD-MPOS"] = res["case_id"]
    c.state["timings"]["TD-MPOS"] = {
        "uploaded_at": res["uploaded_at"],
        "results_at": res["finished_at"],
        "elapsed_sec": res["elapsed_sec"],
    }
    c.state["sample_results"].setdefault("TD-MPOS", {}).update({
        "uploaded_at": res["uploaded_at"],
        "results_at": res["finished_at"],
    })

    cf.open_case(c, res["case_id"], role="Checker")
    summary = cf.read_case_summary(c)
    c.state["sample_results"]["TD-MPOS"]["ai_verdict"] = summary["verdict"]
    c.shot("td_mpos_case_opened")
    c.check(
        summary["status"] in ("Waiting review", "Pending Check"),
        f"Case {res['case_id']} status is '{summary['status']}' (waiting Checker review)",
        f"Expected Waiting review / Pending Check, got '{summary['status']}'",
    )
    c.check(
        summary["verdict"] in ("Pass", "Fail", "Manual review"),
        f"Findings and verdict populated: verdict={summary['verdict']}, P/I={summary['pi_badge']}, FNA={summary['fna_badge']}, PAD={summary['pad_badge']}",
        f"No verdict found on {res['case_id']}",
    )


@tc("TC-UPL-03")
def upl_03(c):
    """Upload CFF forms as TIFF, JPG and PNG (FR-FR-01)."""
    if c.args.skip_uploads:
        raise Blocked("Skipped upload test (--skip-uploads).")

    formats = [
        ("PNG", config.CRAFTED_DIR / "TD-MPOS.png"),
        ("JPG", config.CRAFTED_DIR / "TD-MPOS.jpg"),
        ("TIFF", config.CRAFTED_DIR / "TD-MPOS.tiff"),
    ]
    outcomes = {}
    for fmt, fpath in formats:
        res = cf.upload_form(c, fpath, stem_override=f"TD-FMT-{fmt}", unique=True, role="Checker")
        outcomes[fmt] = res
        c.note(f"{fmt}: status={res['status']} case={res['case_id'] or '-'} err={res['error'] or 'none'}")
    c.shot("upload_png_jpg_tiff")

    failed_fmts = [f"{fmt} ({r['error']})" for fmt, r in outcomes.items() if not r["ok"]]
    c.check(
        not failed_fmts,
        "PNG, JPG, and TIFF forms all accepted and read",
        f"FR-FR-01 failure — unsupported or failed format(s): {'; '.join(failed_fmts)}",
        el=c.page.locator("#docs"),
        el_label="TIFF not accepted (portal allows PDF/PNG/JPEG/WEBP)",
    )


@tc("TC-UPL-04")
def upl_04(c):
    """Upload a CFF form as CSV from GE's system (FR-FR-01, SOW assumption 6)."""
    if c.args.skip_uploads:
        raise Blocked("Skipped upload test (--skip-uploads).")
    csv_path = config.CRAFTED_DIR / "TD-SAMPLE.csv"
    res = cf.upload_form(c, csv_path, stem_override="TD-SAMPLE-CSV", unique=True, timeout_sec=20, role="Checker")
    c.shot("upload_csv_attempt")
    c.check(
        res["ok"],
        f"CSV form accepted and processed -> {res['case_id']}",
        f"SOW/FRS gap (FR-FR-01, SOW assumption 6): CSV upload refused by portal ({res['error']}).",
        el=c.page.locator("#docs"),
        el_label="CSV rejected by Add forms DropZone",
    )


@tc("TC-UPL-05")
def upl_05(c):
    """Upload the Quotation file (TIFF) attached to a case (FR-QC-01)."""
    if c.args.skip_uploads:
        raise Blocked("Skipped upload test (--skip-uploads).")
    cid = cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, role="Checker")
    cf.open_case(c, cid, role="Checker")
    qcard = cf.area_card(c, "Quotation cross-check")
    accept_attr = qcard.locator("input[type='file']").first.get_attribute("accept") or ""
    c.shot("quotation_dropzone_accept")
    if "tiff" not in accept_attr.lower() and ".tif" not in accept_attr.lower():
        c.check(
            False,
            "Quotation DropZone accepts TIFF format",
            f"FR-QC-01 gap: Quotation upload only accepts '{accept_attr}' — TIFF quotation files are not accepted.",
            el=qcard,
            el_label=f"Quotation accept='{accept_attr}' (no TIFF)",
        )
    tiff_q = config.CRAFTED_DIR / "TD-QUOTATION.tiff"
    summary = cf.upload_quotation(c, cid, tiff_q)
    c.check(bool(summary["quotation_rows"]), "TIFF quotation uploaded and cross-checked")


@tc("TC-UPL-06")
def upl_06(c):
    """Any role (Checker, Approver, Admin) can upload a CFF form (UC-AUTH-03, FR-QC-01)."""
    if c.args.skip_uploads:
        raise Blocked("Skipped upload test (--skip-uploads).")

    uploads_plan = [
        ("Checker", "CFF-2001", config.CFF_SAMPLES_DIR / "CFF-2001.form.pdf"),
        ("Approver", "CFF-2002", config.CFF_SAMPLES_DIR / "CFF-2002.form.pdf"),
        ("Admin", "CFF-2003", config.CFF_SAMPLES_DIR / "CFF-2003.form.pdf"),
    ]
    for role, key, fpath in uploads_plan:
        res = cf.upload_form(c, fpath, stem_override=f"{key}-{role}", unique=True, role=role)
        c.check(
            res["ok"],
            f"{role} uploaded {fpath.name} -> {res['case_id']} ({res['elapsed_sec']}s)",
            f"{role} could not upload {fpath.name}: {res['error']}",
        )
        # Cache for Module 11 (CR2 Quotation Check) so we do not upload these again
        c.state["cases"][key] = res["case_id"]
        c.shot(f"upload_by_{role.lower()}")


@tc("TC-UPL-07")
def upl_07(c):
    """Unsupported file type (.docx) is refused with a message naming allowed formats (FR-FR-01)."""
    docx_path = config.CRAFTED_DIR / "TD-UNSUPPORTED.docx"
    res = cf.upload_form(c, docx_path, stem_override="TD-UNSUPPORTED", unique=True, timeout_sec=15, role="Checker")
    c.shot("unsupported_docx_refused")
    c.check(
        res["status"] == "failed",
        f".docx upload refused (status=Failed, message='{res['error']}')",
        f"Expected .docx upload to be refused, but status was '{res['status']}'",
    )
    err_low = res["error"].lower()
    c.check(
        "pdf" in err_low and ("png" in err_low or "jpeg" in err_low),
        f"Refusal message names allowed formats: '{res['error']}'",
        f"Refusal message did not name allowed formats: '{res['error']}'",
    )
