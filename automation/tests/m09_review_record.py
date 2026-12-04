"""09 Review Record (TC-REC-01 .. TC-REC-02)."""
import re

import cff_flow as cf
from core import Blocked, tc


def _find_approved_case(c):
    if c.state.get("approved_cases"):
        return c.state["approved_cases"][0]
    cf.goto_master_list(c, role="Checker")
    rows = c.page.locator("main tbody tr").filter(has_text="Approved")
    if rows.count():
        m = re.search(r"\b(UPL-\d+|CFF-\d+)\b", rows.first.inner_text())
        if m:
            return m.group(1)
    raise Blocked("No Approved case available yet. Run TC-APR-01 or TC-E2E-01 first.")


@tc("TC-REC-01")
def rec_01(c):
    """Review record holds the full read-only history of an Approved case (FR-AP-05)."""
    cid = _find_approved_case(c)
    cf.open_case(c, cid, role="Checker")
    s = cf.read_case_summary(c)
    c.shot("rec01_approved_review_record", full=True)

    c.check(s["status"] == "Approved", f"{cid} status is Approved")
    c.check(s["verdict"] in ("Pass", "Fail"), f"Final verdict recorded: {s['verdict']}")
    c.check("From the form" in s["pi_text"], "Extracted fields shown on review record")
    c.check(bool(s["pi_badge"]) and bool(s["fna_badge"]) and bool(s["pad_badge"]),
            f"All area findings recorded: P/I={s['pi_badge']}, FNA={s['fna_badge']}, PAD={s['pad_badge']}")
    c.check("Comment" in s["result_text"], "Checker comment recorded on Result card")
    c.check("Audit Trail" in s["full_text"], "Case Audit Trail history visible on review record")
    # Confirm read-only (no edit/confirm/approve controls)
    for btn_name in ("Confirm result", "Approve", "Reject", "Override"):
        c.check(
            c.page.get_by_role("button", name=btn_name, exact=True).count() == 0,
            f"Read-only: no '{btn_name}' button on Approved case {cid}",
        )


@tc("TC-REC-02")
def rec_02(c):
    """Download the final verdict for an Approved case (FR-AP-05, FR-OU-02, PGECFFR-31)."""
    cid = _find_approved_case(c)
    cf.open_case(c, cid, role="Checker")
    dl_btn = c.page.get_by_role("button", name="Download final verdict", exact=True)
    c.shot("rec02_case_download_check")

    if dl_btn.count() > 0:
        path = c.download(lambda: dl_btn.first.click())
        content = path.read_text(encoding="utf-8", errors="ignore")
        c.check(path.stat().st_size > 0, f"Downloaded final verdict file '{path.name}' ({path.stat().st_size} bytes)")
        c.check(
            cid in content and ("Approved" in content or "Pass" in content or "Fail" in content),
            f"Final verdict file contains case {cid} and verdict details",
            f"Downloaded file missing expected case/verdict content: {content[:200]}",
        )
        return

    c.check(
        False,
        "Per-case Download final verdict button available on Approved case",
        f"FR-OU-02 gap: No per-case 'Download final verdict' button exists on Approved case {cid}.",
        el=cf.area_card(c, "Result"),
        el_label="No per-case verdict download button",
    )
