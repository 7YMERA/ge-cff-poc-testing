"""08 Admin Read-only (TC-ADM-01 .. TC-ADM-02)."""
import re

import cff_flow as cf
from core import Blocked, tc


def _cases_by_status(c):
    """Read Master List as Admin and return dict mapping status -> list of case IDs."""
    cf.goto_master_list(c, role="Admin")
    by_st = {}
    rows = c.page.locator("main tbody tr")
    for i in range(rows.count()):
        txt = rows.nth(i).inner_text()
        m = re.search(r"\b(UPL-\d+|CFF-\d+)\b", txt)
        if not m:
            continue
        cid = m.group(1)
        for st in ("Waiting review", "Waiting approval", "Approved", "Rejected"):
            if st in txt:
                by_st.setdefault(st, []).append(cid)
                break
    return by_st


@tc("TC-ADM-01")
def adm_01(c):
    """Admin sees every case at every stage and can open their review records (UC-AUTH-03)."""
    by_st = _cases_by_status(c)
    c.shot("adm01_admin_master_list")
    c.check(bool(by_st), f"Admin sees cases across statuses: { {k: len(v) for k, v in by_st.items()} }",
            "Admin sees 0 cases on Master List")

    opened = []
    for st in ("Waiting review", "Waiting approval", "Approved", "Rejected"):
        cids = by_st.get(st, [])
        if not cids:
            continue
        cid = cids[0]
        cf.open_case(c, cid, role="Admin")
        s = cf.read_case_summary(c)
        c.check(s["status"] == st, f"Admin opened {st} case {cid} (verdict={s['verdict']})")
        c.check("Audit Trail" in s["full_text"], f"Audit Trail / review record visible to Admin on {cid}")
        opened.append(f"{st}:{cid}")

    c.shot("adm01_admin_opened_case")
    c.check(len(opened) >= 1, f"Admin viewed cases across statuses: {', '.join(opened)}")


@tc("TC-ADM-02")
def adm_02(c):
    """Admin has no check, override, feedback edit, or approval actions (UC-AUTH-03)."""
    by_st = _cases_by_status(c)
    targets = []
    for st in ("Waiting review", "Waiting approval"):
        if by_st.get(st):
            targets.append((st, by_st[st][0]))
    if not targets:
        raise Blocked("Need at least one Waiting review or Waiting approval case to test Admin read-only restrictions.")

    forbidden_buttons = ("Confirm result", "Approve", "Reject", "Accept", "Override")
    for st, cid in targets:
        cf.open_case(c, cid, role="Admin")
        c.shot(f"adm02_readonly_{st.lower().replace(' ', '_')}")
        found = []
        for name in forbidden_buttons:
            if c.page.get_by_role("button", name=name, exact=True).count() > 0:
                found.append(f"button:{name}")
        if c.page.locator("#case-comment").count() > 0:
            found.append("#case-comment")
        if c.page.locator("#reject-reason").count() > 0:
            found.append("#reject-reason")
        c.check(
            not found,
            f"Admin has zero review/approval edit controls on {st} case {cid}",
            f"Admin unexpectedly sees restricted controls on {cid} ({st}): {found}",
        )
