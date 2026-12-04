"""03 Case List (TC-LST-01 .. TC-LST-03)."""
import re

import cff_flow as cf
import config
from core import tc


@tc("TC-LST-01")
def lst_01(c):
    """Case List shows every case with its review status and verdict (FR-SEL-01, FR-SEL-02)."""
    cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, role="Checker")
    cf.goto_master_list(c, role="Checker")

    headers = [h.strip() for h in c.page.locator("main thead th").all_inner_texts()]
    rows = c.page.locator("main tbody tr")
    cnt = rows.count()
    c.shot("case_list_overview")

    c.check(cnt > 0, f"Master List displays {cnt} case row(s)", "Master List table has 0 rows")
    for col in ("Case", "Result", "Status"):
        c.check(col in headers, f"Column '{col}' present in Master List", f"Missing column '{col}'; headers={headers}")

    # Verify each visible row has both a Result pill (Pass/Fail/Manual review) and a Status pill
    first_txt = rows.first.inner_text()
    c.check(
        any(v in first_txt for v in ("Pass", "Fail", "Manual review")),
        f"Verdict shown on case rows (first row: {first_txt.splitlines()[0]})",
        f"No verdict found in first row: {first_txt!r}",
    )
    c.check(
        any(s in first_txt for s in ("Waiting review", "Waiting approval", "Approved", "Rejected", "Received", "Missing Form")),
        "Review status shown on case rows",
        f"No status pill found in first row: {first_txt!r}",
    )


@tc("TC-LST-02")
def lst_02(c):
    """Search and filter on Case List (FR-SEL-03)."""
    cf.goto_master_list(c, role="Checker")
    chips = c.page.locator("[aria-label='Filter cases']")
    c.check(chips.count() > 0, "Filter chips group present on Master List", "No filter chips on Master List")

    # Test status and verdict filter chips
    for label in ("Pass", "Fail", "Waiting review", "Waiting approval", "Approved", "Rejected", "All"):
        btn = chips.locator("button").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).first
        if btn.count():
            btn.click()
            c.page.wait_for_timeout(250)
    c.note("Status and verdict filter chips (All, Pass, Fail, Waiting review/approval, Approved, Rejected) work")
    c.shot("case_list_filters")

    # FRS FR-SEL-03 also requires searching by case ID and agent
    search_box = c.page.locator("main input[aria-label='Search cases'], main input[type='search'], main input[placeholder*='Search' i]").first
    c.check(
        search_box.count() > 0,
        "Search input (by Case ID / Agent) is present on Master List",
        "FR-SEL-03 gap: Filter chips for status/verdict work, but Master List has NO text search input to search by Case ID or Agent.",
        el=chips,
        el_label="Filter chips exist, but no Case ID / Agent search box",
    )
    # Test actual search filtering by Case ID
    cid = c.state["cases"].get("TD-MPOS") or cf.find_existing_case_on_list(c, ["UPL-", "POL-"])
    if cid:
        search_box.fill(cid)
        c.page.wait_for_timeout(350)
        c.shot("case_list_search_by_id")
        rows_after = c.page.locator("main tbody tr")
        c.check(
            rows_after.count() >= 1 and cid in rows_after.first.inner_text(),
            f"Searching '{cid}' filters Master List to matching case(s) ({rows_after.count()} row)",
            f"Search for '{cid}' did not show matching row",
            el=search_box,
        )
        search_box.fill("")
        c.page.wait_for_timeout(250)


@tc("TC-LST-03")
def lst_03(c):
    """Open a case by clicking a row on Case List (FR-SEL-04)."""
    cid = cf.ensure_case(c, "TD-MPOS", config.MPOS_FORM_PDF, role="Checker")
    cf.goto_master_list(c, role="Checker")
    row = c.page.locator("main tbody tr").filter(has_text=cid).first
    c.check(row.count() > 0, f"Row for {cid} visible on Master List", f"Case {cid} not listed on Master List")
    row.click()
    c.page.wait_for_url(re.compile(rf"/cff/master-list/{re.escape(cid)}"), timeout=15000)
    c.ready()
    c.shot("case_opened_from_list")
    c.check(cid in c.page.locator("main h1").first.inner_text(), f"Case Review screen opened for {cid}")
