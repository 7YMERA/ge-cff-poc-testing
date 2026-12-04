"""01 Login (TC-LOG-01 .. TC-LOG-04)."""
import re

import cff_flow as cf
import config
from core import Blocked, tc


@tc("TC-LOG-01")
def log_01(c):
    """Log in as each role (Checker, Approver, Admin)."""
    for role in ("Checker", "Approver", "Admin"):
        p = c.as_role(role, force_relogin=True)
        c.check("/cff" in p.url, f"{role} signed in (URL: {p.url})", f"{role} failed to reach CFF portal: {p.url}")
        hdr = p.locator("header").first.inner_text() if p.locator("header").count() else p.inner_text("body")
        c.check(role in hdr, f"Header displays role '{role}'", f"Role '{role}' not shown in header: {hdr!r}")
        cf.goto_master_list(c)
        c.check("Master List" in c.main_text(), f"{role} reached Master List (Case List)")
        # Verify role-specific UI: Admin can edit Review Rules; Checker/Approver cannot
        c.nav("/cff/rules")
        c.page.wait_for_selector("main h1:has-text('Review rules')", timeout=10000)
        can_edit_rules = c.page.locator("#rule-pi").count() > 0
        if role == "Admin":
            c.check(can_edit_rules, "Admin sees Review rules editor (#rule-pi)", "Admin should see Review rules editor")
        else:
            c.check(not can_edit_rules, f"{role} does not see Review rules editor", f"{role} unexpectedly sees Review rules editor")
        c.shot(f"logged_in_{role.lower()}")


@tc("TC-LOG-02")
def log_02(c):
    """Log in with a wrong password."""
    if c.args.mock:
        raise Blocked("Mock mode accepts any password by design; run against live portal to verify Cognito rejection.")
    ctx = c.fresh_context()
    page = ctx.new_page()
    try:
        page.goto(config.BASE_URL + "/sign-in", wait_until="domcontentloaded")
        page.wait_for_selector("#login-email", timeout=15000)
        page.fill("#login-email", config.ACCOUNTS["Checker"]["email"])
        page.fill("#login-password", "Wrong-Password-NotValid-999!")
        page.click("button[type=submit]")
        page.wait_for_timeout(3000)
        c.shot("wrong_password", page=page)
        alerts = page.locator("[role='alert']").all_inner_texts()
        body = page.inner_text("body")
        c.check("/sign-in" in page.url, "Stays on /sign-in after wrong password", f"Unexpectedly navigated to {page.url}")
        c.check(bool(alerts), f"Error alert displayed: {alerts}", "No [role='alert'] error message shown on wrong password")
        c.check("Master List" not in body and "UPL-" not in body, "No case data exposed after failed login")
    finally:
        ctx.close()


@tc("TC-LOG-03")
def log_03(c):
    """Open the portal without logging in (private window -> direct /cff/master-list)."""
    ctx = c.fresh_context()
    page = ctx.new_page()
    try:
        page.goto(config.BASE_URL + "/cff/master-list", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        c.shot("unauthenticated_redirect", page=page)
        body = page.inner_text("body")
        c.check("/sign-in" in page.url, f"Redirected to /sign-in (URL: {page.url})", f"Did not redirect to /sign-in; URL={page.url}")
        c.check(page.locator("#login-email").count() > 0, "Login form is displayed")
        c.check("Master List" not in body and "UPL-" not in body, "No case data shown without authentication")
    finally:
        ctx.close()


@tc("TC-LOG-04")
def log_04(c):
    """Reset password from the Login screen (UC-AUTH-05)."""
    ctx = c.fresh_context()
    page = ctx.new_page()
    try:
        page.goto(config.BASE_URL + "/sign-in", wait_until="domcontentloaded")
        page.wait_for_selector("#login-email", timeout=15000)
        forgot = page.locator("a, button").filter(has_text=re.compile(r"forgot\s+password|reset\s+password", re.I))
        if forgot.count() == 0:
            msg = "SOW/FRS gap (UC-AUTH-05): No 'Forgot password' link or button exists on the Login screen (/sign-in)."
            c.shot(
                "FAILED_no_forgot_password",
                page=page,
                highlight=(page.locator("form"), "No Forgot password link on /sign-in"),
                banner=f"TEST FAILED  TC-LOG-04:  {msg}",
                banner_bg="#c00000",
            )
            raise AssertionError(msg)
        forgot.first.click()
        page.wait_for_selector("#reset-email", timeout=10000)
        c.shot("forgot_password_screen", page=page)
        c.note("Forgot password? button opens Reset your password screen (#reset-email & Send code visible)")
        raise Blocked("Forgot password screen is implemented (#reset-email + Send code verified); completing the Cognito email verification code reset requires live mailbox access.")
    finally:
        ctx.close()
