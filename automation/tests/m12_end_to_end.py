"""12 End-to-End (TC-E2E-01 .. TC-E2E-03)."""
import cff_flow as cf
import config
from core import Blocked, tc


@tc("TC-E2E-01")
def e2e_01(c):
    """Passing case (TD-CFF-01) through the full flow: Upload -> Quotation -> Checker -> Approver -> Record & CSV."""
    if c.args.skip_uploads:
        raise Blocked("Full E2E upload flow skipped (--skip-uploads).")

    # 1. Upload CFF form + matching quotation
    cid = cf.ensure_case(c, "TD-CFF-01-E2E", config.CRAFTED_DIR / "TD-CFF-01.pdf", role="Checker", force_new=True)
    s = cf.upload_quotation(c, cid, config.CRAFTED_DIR / "TD-CFF-01.quotation.pdf")
    c.check(s["verdict"] == "Pass", f"{cid}: Initial AI verdict is Pass (P/I={s['pi_badge']}, FNA={s['fna_badge']}, PAD={s['pad_badge']})",
            f"Expected Pass on TD-CFF-01, got '{s['verdict']}' (P/I={s['pi_badge']}, FNA={s['fna_badge']}, PAD={s['pad_badge']})")

    # 2. Checker writes comment and confirms / forwards
    cf.checker_confirm(c, "E2E passing case verified: P/I 20%, FNA 100%, PAD medical card matches need, quotation matched.")
    c.state["confirmed_cases"].append(cid)
    c.check(cf.read_case_summary(c)["status"] == "Waiting approval", f"{cid}: Forwarded to Waiting approval")

    # 3. Approver approves
    cf.open_case(c, cid, role="Approver")
    cf.approver_approve(c)
    c.state["approved_cases"].append(cid)
    s_final = cf.read_case_summary(c)
    c.shot("e2e_01_approved_pass", full=True)
    c.check(s_final["status"] == "Approved" and s_final["verdict"] == "Pass",
            f"{cid}: Status Approved, Verdict Pass, complete review record & audit trail")

    # 4. Download Master List CSV & verify case is recorded as Approved + Pass
    cf.goto_master_list(c, role="Approver")
    csv_path = c.download(lambda: c.page.get_by_role("button", name="Download CSV", exact=True).click())
    csv_txt = csv_path.read_text(encoding="utf-8-sig")
    c.check(cid in csv_txt and "Approved" in csv_txt, f"{cid} exported in Master List CSV as Approved")


@tc("TC-E2E-02")
def e2e_02(c):
    """Failing case (TD-CFF-02, P/I 35% no reason) through full flow -> Verdict Fail (P/I), Status Approved."""
    if c.args.skip_uploads:
        raise Blocked("Full E2E upload flow skipped (--skip-uploads).")

    cid = cf.ensure_case(c, "TD-CFF-02-E2E", config.CRAFTED_DIR / "TD-CFF-02.pdf", role="Checker", force_new=True)
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    c.check(s["verdict"] == "Fail" and s["pi_badge"] == "Not OK",
            f"{cid}: Initial verdict is Fail on P/I (35%, no reason)",
            f"Expected Fail on P/I for TD-CFF-02, got verdict={s['verdict']}, P/I={s['pi_badge']}")

    comment = "E2E failing case: P/I ratio is 35% (above 30% limit) with no Section M reason provided. Agent must obtain P/I justification."
    cf.checker_confirm(c, comment)
    c.state["confirmed_cases"].append(cid)

    cf.open_case(c, cid, role="Approver")
    cf.approver_approve(c)
    c.state["approved_cases"].append(cid)
    s_final = cf.read_case_summary(c)
    c.shot("e2e_02_approved_fail", full=True)

    c.check(s_final["verdict"] == "Fail", f"{cid}: Final verdict is Fail (P/I)")
    c.check(s_final["status"] == "Approved", f"{cid}: Final status is Approved")
    c.check("P/I" in s_final["result_text"], "Comment / result clearly names the P/I issue")


@tc("TC-E2E-03")
def e2e_03(c):
    """Processing time per case for TD-MPOS (18-page GE sample) is at most 10 minutes (SOW 2)."""
    timing = c.state["timings"].get("TD-MPOS")
    if not timing:
        if c.args.skip_uploads:
            raise Blocked("Processing time requires an actual upload (run without --skip-uploads).")
        res = cf.upload_form(c, config.MPOS_FORM_PDF, stem_override="TD-MPOS-TIME", unique=True, role="Checker")
        c.check(res["ok"], f"TD-MPOS processed -> {res['case_id']}", f"TD-MPOS upload failed: {res['error']}")
        timing = {
            "uploaded_at": res["uploaded_at"],
            "results_at": res["finished_at"],
            "elapsed_sec": res["elapsed_sec"],
        }
        c.state["timings"]["TD-MPOS"] = timing
        c.state["sample_results"].setdefault("TD-MPOS", {}).update({
            "uploaded_at": res["uploaded_at"],
            "results_at": res["finished_at"],
        })
        cf.open_case(c, res["case_id"], role="Checker")
    else:
        cid = c.state["cases"].get("TD-MPOS")
        if cid:
            cf.open_case(c, cid, role="Checker")

    elapsed_sec = timing["elapsed_sec"]
    elapsed_min = round(elapsed_sec / 60.0, 2)
    c.shot("e2e_03_processing_time")
    c.check(
        elapsed_min <= config.SOW_MAX_MINUTES,
        f"TD-MPOS (18 pages) processed in {elapsed_sec}s ({elapsed_min} min) — within SOW 10-minute target",
        f"TD-MPOS took {elapsed_sec}s ({elapsed_min} min), exceeding SOW 10-minute target",
    )
