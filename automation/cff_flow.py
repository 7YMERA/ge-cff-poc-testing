"""Reusable GE CFF portal flows grounded in web/src/pages/cff/* and web/src/components/cff/*."""
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import TimeoutError as PWTimeout

import config
from core import Blocked


# --------------------------------------------------------------------------- #
# File staging (unique names per run to avoid portal duplicate-filename block)
# --------------------------------------------------------------------------- #
def stage_file(c, src_path: Path, stem_override: str = None, unique: bool = True) -> Path:
    src = Path(src_path)
    if not src.exists():
        raise Blocked(f"Test data file not found: {src}")
    stem = stem_override or src.stem
    name = f"{stem}_{c.run_tag}{src.suffix}" if unique else f"{stem}{src.suffix}"
    dst = c.staged_dir / name
    if not dst.exists():
        shutil.copy2(src, dst)
    return dst


# --------------------------------------------------------------------------- #
# Master List & Form Upload
# --------------------------------------------------------------------------- #
def goto_master_list(c, role: str = None):
    if role:
        c.as_role(role)
    if not c.page.url.rstrip("/").endswith("/cff/master-list"):
        c.nav("/cff/master-list")
    c.page.wait_for_selector("main h1:has-text('Master List')", timeout=15000)
    c.ready()


def open_add_forms(c):
    """Ensure the #docs 'Add forms' panel is expanded on /cff/master-list."""
    p = c.page
    if not p.locator("#docs").count() or not p.locator("#docs").is_visible():
        btn = p.get_by_role("button", name="Add forms", exact=True)
        c.check(btn.count() > 0, "Add forms button is visible", "No 'Add forms' button found on Master List")
        btn.first.click()
        p.wait_for_selector("#docs", timeout=10000)
    return p.locator("#docs")


def upload_form(c, file_path: Path, *, stem_override: str = None, unique: bool = True,
                timeout_sec: int = None, role: str = None):
    """Upload a CFF form via Master List -> Add forms DropZone and wait until Processed or Failed.

    Returns dict: {ok, status, case_id, error, filename, uploaded_at, finished_at, elapsed_sec}.
    """
    goto_master_list(c, role=role)
    panel = open_add_forms(c)
    staged = stage_file(c, file_path, stem_override=stem_override, unique=unique)
    fname = staged.name

    # Attach to the hidden file input inside #docs
    file_input = panel.locator("input[type='file']").first
    uploaded_at = datetime.now()
    t0 = time.time()
    file_input.set_input_files(str(staged))

    # Locate this upload's list item (ul li containing filename)
    item = panel.locator("ul li").filter(has_text=fname).first
    item.wait_for(state="visible", timeout=15000)

    max_wait = timeout_sec or config.UPLOAD_TIMEOUT_SEC
    deadline = time.time() + max_wait
    status = "waiting"
    while time.time() < deadline:
        txt = item.inner_text()
        if "Processed" in txt:
            status = "done"
            break
        if "Failed" in txt:
            status = "failed"
            break
        c.page.wait_for_timeout(1200)

    finished_at = datetime.now()
    elapsed = round(time.time() - t0, 1)

    case_id = ""
    error = ""
    if status == "done":
        link = item.locator("a", has_text=re.compile(r"Open\s+(UPL-\d+|CFF-\d+|POL-[A-Za-z0-9-]+)")).first
        if link.count():
            m = re.search(r"(UPL-\d+|CFF-\d+|POL-[A-Za-z0-9-]+)", link.inner_text())
            if m:
                case_id = m.group(1)
        if not case_id:
            # fallback: search Master List table for filename
            row = c.page.locator("main tbody tr").filter(has_text=fname).first
            if row.count():
                m = re.search(r"(UPL-\d+|CFF-\d+|POL-[A-Za-z0-9-]+)", row.inner_text())
                if m:
                    case_id = m.group(1)
    elif status == "failed":
        err_el = item.locator("span.text-fail:not([data-slot='badge'])").first
        if err_el.count():
            error = err_el.inner_text().strip()
        else:
            # Fallback: all text inside the list item excluding filename/status pill
            error = item.inner_text().strip()
    else:
        error = f"Timed out after {max_wait}s waiting for upload '{fname}' to finish reading."

    return {
        "ok": status == "done" and bool(case_id),
        "status": status,
        "case_id": case_id,
        "error": error,
        "filename": fname,
        "uploaded_at": uploaded_at,
        "finished_at": finished_at,
        "elapsed_sec": elapsed,
        "item": item,
    }


def find_existing_case_on_list(c, search_terms):
    """Find an existing case ID on Master List matching any of search_terms (for --skip-uploads)."""
    goto_master_list(c)
    rows = c.page.locator("main tbody tr")
    for i in range(rows.count()):
        txt = rows.nth(i).inner_text()
        if any(term.lower() in txt.lower() for term in search_terms):
            m = re.search(r"\b(UPL-\d+|CFF-\d+)\b", txt)
            if m:
                return m.group(1)
    return None


def ensure_case(c, key: str, src_path: Path, *, role: str = "Checker",
                match_hints=None, force_new: bool = False):
    """Ensure a case for `key` exists in this run (uploading once and caching its case_id).

    If --skip-uploads is set, looks for an existing case on the Master List or raises Blocked.
    """
    if not force_new and key in c.state["cases"]:
        return c.state["cases"][key]

    if c.args.skip_uploads:
        hints = list(match_hints or []) + [key, Path(src_path).stem]
        found = find_existing_case_on_list(c, hints)
        if found:
            c.state["cases"][key] = found
            c.note(f"Reused existing case {found} for {key} (--skip-uploads)")
            return found
        raise Blocked(f"Skipped upload (--skip-uploads) and no existing case matched {key}.")

    stem = key if not force_new else f"{key}_{int(time.time()) % 10000}"
    res = upload_form(c, src_path, stem_override=stem, unique=True, role=role)
    if not res["ok"]:
        raise AssertionError(f"Upload of {key} ({src_path.name}) failed: {res['error']}")

    if not force_new:
        c.state["cases"][key] = res["case_id"]
        c.state["timings"][key] = {
            "uploaded_at": res["uploaded_at"],
            "results_at": res["finished_at"],
            "elapsed_sec": res["elapsed_sec"],
        }
    c.note(f"Uploaded {key} -> {res['case_id']} in {res['elapsed_sec']}s")
    return res["case_id"]


# --------------------------------------------------------------------------- #
# Case Review Page Reading & Actions
# --------------------------------------------------------------------------- #
def open_case(c, case_id: str, role: str = None):
    if role:
        c.as_role(role)
    c.goto(f"/cff/master-list/{case_id}")
    c.page.wait_for_selector("main h1", timeout=15000)
    try:
        c.page.wait_for_selector("main:has-text('Premium / Income ratio')", timeout=12000)
    except PWTimeout:
        pass
    c.ready()


def area_card(c, heading_text: str):
    """Locate one of the CFF area cards ('Premium / Income ratio', 'Financial Needs Analysis',
    'Product Advisory Declaration', 'Quotation cross-check', 'Result')."""
    return c.page.locator("main [data-slot='card']").filter(has_text=heading_text).first


def read_area_badge(card) -> str:
    """Read the status pill inside an area card header (OK / Not OK / Unreadable / N/A)."""
    # AreaTitle renders SectionTitle -> Badge right after title text
    badges = card.locator("[data-slot='badge']")
    for i in range(badges.count()):
        t = badges.nth(i).inner_text().strip()
        if t in ("OK", "Not OK", "Unreadable", "N/A"):
            return t
    return ""


def read_header_pills(c):
    """Return (verdict, status) from PageHead actions pills."""
    head = c.page.locator("main > div").first
    badges = [b.strip() for b in head.locator("[data-slot='badge']").all_inner_texts()]
    verdict = next((b for b in badges if b in ("Pass", "Fail", "Manual review", "Not assessed")), "")
    status = next((b for b in badges if b in ("Waiting review", "Waiting approval", "Approved", "Rejected", "Received")), "")
    return verdict, status


def read_case_summary(c):
    """Parse all key fields, area results, quotation rows, and status from the open Case page."""
    verdict, status = read_header_pills(c)
    pi_card = area_card(c, "Premium / Income ratio")
    fna_card = area_card(c, "Financial Needs Analysis")
    pad_card = area_card(c, "Product Advisory Declaration")
    res_card = area_card(c, "Result")

    q_table = c.page.locator("table[aria-label='Quotation cross-check']")
    q_rows = {}
    if q_table.count():
        trs = q_table.locator("tbody tr")
        for i in range(trs.count()):
            tds = [td.inner_text().strip() for td in trs.nth(i).locator("td").all()]
            if len(tds) >= 4:
                q_rows[tds[0]] = {"form": tds[1], "quotation": tds[2], "result": tds[3]}

    return {
        "title": c.page.locator("main h1").first.inner_text().strip(),
        "verdict": verdict,
        "status": status,
        "pi_badge": read_area_badge(pi_card) if pi_card.count() else "",
        "pi_text": pi_card.inner_text() if pi_card.count() else "",
        "fna_badge": read_area_badge(fna_card) if fna_card.count() else "",
        "fna_text": fna_card.inner_text() if fna_card.count() else "",
        "pad_badge": read_area_badge(pad_card) if pad_card.count() else "",
        "pad_text": pad_card.inner_text() if pad_card.count() else "",
        "result_text": res_card.inner_text() if res_card.count() else "",
        "quotation_rows": q_rows,
        "full_text": c.main_text(),
    }


def checker_decide_area(c, card_heading: str, accept: bool, reason: str):
    """On a drafted case as Checker, accept or reject an area with a reason."""
    card = area_card(c, card_heading)
    override_btn = card.get_by_role("button", name="Override", exact=True)
    if override_btn.count() and override_btn.is_visible():
        override_btn.click()
        c.page.wait_for_timeout(300)

    inp = card.locator("input[placeholder='Reason (required)']").first
    inp.wait_for(state="visible", timeout=8000)
    inp.fill(reason)
    btn_name = "Accept" if accept else "Reject"
    card.get_by_role("button", name=btn_name, exact=True).click()
    expected_pill = "Checker accepted" if accept else "Checker rejected"
    card.get_by_text(expected_pill, exact=False).first.wait_for(state="visible", timeout=15000)
    c.ready()
    return card


def checker_confirm(c, comment: str):
    """Fill #case-comment and click Confirm result; waits for status Waiting approval."""
    c.page.fill("#case-comment", comment)
    c.page.get_by_role("button", name="Confirm result", exact=True).click()
    c.page.locator("main").get_by_text("Waiting approval", exact=True).first.wait_for(state="visible", timeout=15000)
    c.ready()


def approver_approve(c):
    c.page.get_by_role("button", name="Approve", exact=True).click()
    c.page.locator("main").get_by_text("Approved", exact=True).first.wait_for(state="visible", timeout=15000)
    c.ready()


def approver_reject(c, reason: str):
    c.page.fill("#reject-reason", reason)
    c.page.get_by_role("button", name="Reject", exact=True).click()
    c.page.locator("main").get_by_text("Rejected", exact=True).first.wait_for(state="visible", timeout=15000)
    c.ready()


# --------------------------------------------------------------------------- #
# Quotation Cross-Check (CR #2)
# --------------------------------------------------------------------------- #
def upload_quotation(c, case_id: str, quotation_path: Path, *, timeout_sec: int = None):
    """Upload a quotation PDF/image on a drafted case as Checker and return parsed cross-check rows."""
    open_case(c, case_id, role="Checker")
    qcard = area_card(c, "Quotation cross-check")
    c.check(qcard.count() > 0, "Quotation cross-check card is visible", "Quotation cross-check card not found on Case page")
    inp = qcard.locator("input[type='file']").first
    c.check(inp.count() > 0, "Quotation upload input is available", "Quotation upload DropZone not editable (is the case drafted?)")

    inp.set_input_files(str(quotation_path))
    max_wait = timeout_sec or config.QUOTATION_TIMEOUT_SEC
    deadline = time.time() + max_wait

    # Wait for reading spinner to appear/disappear and table or toast error to settle
    c.page.wait_for_timeout(1200)
    while time.time() < deadline:
        txt = qcard.inner_text()
        if "Reading the quotation" not in txt and qcard.locator("table[aria-label='Quotation cross-check']").count():
            break
        # Check if toast reported an error
        al = [a for a in c.alerts() if any(k in a.lower() for k in ("could not", "unsupported", "invalid", "error", "larger"))]
        if al and "Reading the quotation" not in txt:
            break
        c.page.wait_for_timeout(1000)
    c.ready()
    return read_case_summary(c)


# --------------------------------------------------------------------------- #
# FPMS Selection (CR #1)
# --------------------------------------------------------------------------- #
def load_fpms(c, fpms_path: Path, role: str = "Checker"):
    goto_master_list(c, role=role)
    btn = c.page.get_by_role("button", name="FPMS file", exact=True)
    c.check(btn.count() > 0, "FPMS file button is visible", "No 'FPMS file' button on Master List")
    if btn.get_attribute("aria-expanded") != "true":
        btn.click()
        c.page.wait_for_selector("text=FPMS extraction file", timeout=8000)

    card = c.page.locator("main [data-slot='card']").filter(has_text="FPMS extraction file").first
    card.locator("input[type='file']").first.set_input_files(str(fpms_path))
    card.locator("p[role='status']").first.wait_for(state="visible", timeout=10000)
    c.page.wait_for_timeout(400)

    status_txt = card.locator("p[role='status']").first.inner_text().strip()
    selected = []
    sel_tbl = card.locator("table[aria-label='Selected cases'] tbody tr")
    for i in range(sel_tbl.count()):
        tds = [td.inner_text().strip() for td in sel_tbl.nth(i).locator("td").all()]
        if len(tds) >= 6:
            selected.append({
                "agent": tds[0], "policy": tds[1], "product": tds[2],
                "life_priority": tds[3], "option": tds[4], "exceptions": tds[5],
            })

    excluded = []
    exc_tbl = card.locator("table[aria-label='Cases not selected'] tbody tr")
    for i in range(exc_tbl.count()):
        tds = [td.inner_text().strip() for td in exc_tbl.nth(i).locator("td").all()]
        if len(tds) >= 3:
            excluded.append({"agent": tds[0], "policy": tds[1], "why": tds[2]})

    return {"card": card, "status": status_txt, "selected": selected, "excluded": excluded}


# --------------------------------------------------------------------------- #
# Review Rules (Admin — CR #1)
# --------------------------------------------------------------------------- #
def set_review_rules(c, pi_limit: int = None, fna_limit: int = None):
    """Switch to Admin, open /cff/rules, update limits if different, and save."""
    c.as_role("Admin")
    c.nav("/cff/rules")
    c.page.wait_for_selector("#rule-pi", timeout=15000)
    c.ready()

    changed = False
    if pi_limit is not None and c.page.input_value("#rule-pi").strip() != str(pi_limit):
        c.page.fill("#rule-pi", str(pi_limit))
        changed = True
    if fna_limit is not None and c.page.input_value("#rule-fna").strip() != str(fna_limit):
        c.page.fill("#rule-fna", str(fna_limit))
        changed = True

    if changed:
        save_btn = c.page.get_by_role("button", name="Save the rules", exact=True)
        save_btn.wait_for(state="visible", timeout=5000)
        save_btn.click()
        # Wait until save finishes (button becomes disabled again because draft == saved)
        c.page.wait_for_function(
            "() => { const b = [...document.querySelectorAll('button')].find(x => x.innerText.trim()==='Save the rules'); return b && b.disabled; }",
            timeout=15000,
        )
        c.ready()
    return changed


def reset_default_rules(c):
    """Housekeeping: restore P/I=30 and FNA=110."""
    try:
        set_review_rules(c, pi_limit=config.DEFAULT_PI_LIMIT, fna_limit=config.DEFAULT_FNA_LIMIT)
    except Exception:
        pass
