"""Core Playwright framework for GE CFF Review POC: registry, multi-role context, red-box/green-banner evidence."""
import re
import time
import traceback
from pathlib import Path

from playwright.sync_api import Error as PWError
from playwright.sync_api import Locator as _PWLocator
from playwright.sync_api import TimeoutError as PWTimeout

import config


# --------------------------------------------------------------------------- #
# Automatic element tracking for PASS / FAIL red-box screenshots
# --------------------------------------------------------------------------- #
_CURRENT = {"ctx": None, "busy": False}
_TRACKED = (
    "click", "dblclick", "fill", "type", "press", "check", "uncheck",
    "select_option", "set_input_files", "hover", "tap",
)
_READS = (
    "inner_text", "text_content", "input_value", "inner_html", "is_visible",
    "is_enabled", "is_disabled", "is_checked", "is_editable", "get_attribute",
    "all_inner_texts", "all_text_contents", "count",
)
_TOO_WIDE = {"main", "body", "html", ":root", "form", "table", "main table"}


def _track(name):
    orig = getattr(_PWLocator, name)
    if getattr(orig, "_qa_tracked", False):
        return orig

    def wrapper(self, *a, **k):
        c = _CURRENT["ctx"]
        if c is not None:
            c._last_action = (self, name)
        return orig(self, *a, **k)

    wrapper._qa_tracked = True
    wrapper.__wrapped__ = orig
    return wrapper


def _track_read(name):
    orig = getattr(_PWLocator, name)
    if getattr(orig, "_qa_read", False):
        return orig

    def wrapper(self, *a, **k):
        res = orig(self, *a, **k)
        c = _CURRENT["ctx"]
        if c is not None and not _CURRENT.get("busy"):
            try:
                c._seen(self)
            except Exception:
                pass
        return res

    wrapper._qa_read = True
    wrapper.__wrapped__ = orig
    return wrapper


for _n in _TRACKED:
    if hasattr(_PWLocator, _n):
        setattr(_PWLocator, _n, _track(_n))
for _n in _READS:
    if hasattr(_PWLocator, _n):
        setattr(_PWLocator, _n, _track_read(_n))


_OVERLAY_JS = """(items) => {
  document.querySelectorAll('[data-qa-hl]').forEach(e => e.remove());
  for (const it of items) {
    if (it.banner) {
      const b = document.createElement('div'); b.setAttribute('data-qa-hl', '1'); b.textContent = it.banner;
      b.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:2147483647;background:' + (it.bg || '#c00000') + ';color:#fff;' +
        'font:600 13px/1.35 Arial,sans-serif;padding:5px 10px;box-shadow:0 2px 6px rgba(0,0,0,.45);pointer-events:none';
      document.body.appendChild(b); continue;
    }
    const d = document.createElement('div'); d.setAttribute('data-qa-hl', '1');
    d.style.cssText = `position:fixed;left:${it.x - 4}px;top:${it.y - 4}px;width:${it.w + 8}px;height:${it.h + 8}px;` +
      'border:3px solid #ff0000;border-radius:5px;z-index:2147483646;pointer-events:none;' +
      'box-shadow:0 0 0 2px rgba(255,255,255,.9),0 0 10px rgba(255,0,0,.6)';
    const t = document.createElement('div'); t.setAttribute('data-qa-hl', '1'); t.textContent = it.label;
    t.style.cssText = `position:fixed;left:${Math.max(2, Math.min(it.x - 4, window.innerWidth - 600))}px;top:0px;` +
      'max-width:580px;background:#ff0000;color:#fff;font:600 12px/1.3 Arial,sans-serif;padding:3px 7px;' +
      'border-radius:3px;z-index:2147483647;pointer-events:none;white-space:normal;visibility:hidden';
    document.body.appendChild(d);
    if (!it.label) continue;
    document.body.appendChild(t);
    const lh = t.offsetHeight;
    const top = (it.y - 8 - lh > 32) ? it.y - 8 - lh : it.y + it.h + 8;
    t.style.top = top + 'px'; t.style.visibility = 'visible';
  }
}"""


def _loc_text(loc):
    s = str(loc)
    m = re.search(r"selector='(.*)'>?$", s)
    return (m.group(1) if m else s)[:160]


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
class Blocked(Exception):
    """Raised when a scenario cannot be executed automatically (missing credentials,
    skipped uploads, external inbox interaction, etc.). Reported as 'Blocked'."""


PRE_LOGIN = set()
REGISTRY = {}


def tc(*ids):
    def deco(fn):
        for i in ids:
            REGISTRY[i] = fn
        return fn
    return deco


def manual(tc_id, reason):
    def _fn(c):
        raise Blocked(reason)
    REGISTRY[tc_id] = _fn


# --------------------------------------------------------------------------- #
# Run Context (multi-role Playwright helper)
# --------------------------------------------------------------------------- #
class Ctx:
    def __init__(self, browser, args, outdir: Path, run_tag: str):
        self.browser = browser
        self.args = args
        self.outdir = outdir
        self.run_tag = run_tag
        self.evid_dir = outdir / "evidence"
        self.dl_dir = outdir / "downloads"
        self.staged_dir = outdir / "staged"
        self.evid_dir.mkdir(parents=True, exist_ok=True)
        self.dl_dir.mkdir(parents=True, exist_ok=True)
        self.staged_dir.mkdir(parents=True, exist_ok=True)

        self.tc_id = ""
        self.evidence = []
        self.notes = []
        self.net_errors = []
        self.console_errors = []
        self._shot_n = 0
        self._marks = []
        self._last_action = None
        self._inspected = []
        self._urls_seen = set()
        self._pass_marks = []
        self._pass_shot_path = None
        self.proof = None
        self._drawn = 0
        _CURRENT["ctx"] = self

        # Multi-role browser contexts so Checker/Approver/Admin stay signed in across scenarios
        self._role_sessions = {}   # role -> (context, page)
        self.active_role = None
        self.context = None
        self.page = None

        # Shared state across tests in the same run
        self.state = {
            "cases": {},           # logical key (e.g. 'TD-MPOS', 'TD-CFF-01', 'CFF-2002') -> case_id ('UPL-xxx')
            "timings": {},         # logical key -> {uploaded_at, results_at, elapsed_sec}
            "sample_results": {},  # row_key -> dict for Sample Case Results sheet
            "confirmed_cases": [], # list of case_ids confirmed in this run
            "approved_cases": [],  # list of case_ids approved in this run
            "rejected_cases": [],  # list of case_ids rejected in this run
            "quotations_done": set(),
        }

    # ---------------- browser & multi-role plumbing ---------------- #
    def _create_context(self):
        ctx = self.browser.new_context(
            viewport={"width": 1440, "height": 900},
            accept_downloads=True,
        )
        ctx.set_default_timeout(15000)
        page = ctx.new_page()
        self._hook(page)
        ctx.on("page", self._hook)
        return ctx, page

    def _hook(self, page):
        page.on("response", self._on_response)
        page.on("pageerror", lambda e: self.console_errors.append(str(e)[:300]))

    def _on_response(self, r):
        try:
            if r.status >= 400 and "/assets/" not in r.url and "favicon" not in r.url:
                self.net_errors.append(f"HTTP {r.status} {r.request.method} {r.url[:160]}")
        except Exception:
            pass

    def fresh_context(self):
        """Independent, logged-out browser context (like a private window)."""
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        ctx.set_default_timeout(15000)
        return ctx

    def close_all(self):
        for role, (ctx, _page) in list(self._role_sessions.items()):
            try:
                ctx.close()
            except Exception:
                pass
        self._role_sessions.clear()

    def _require_creds(self, role: str):
        acc = config.ACCOUNTS[role]
        email = acc["email"]
        pwd = acc["password"]
        if not self.args.mock and not pwd:
            raise Blocked(
                f"Missing password for {role} ({email}). "
                "Set GE_PASSWORD or role-specific password in automation/.env (or pass --mock against local dev)."
            )
        return email, pwd

    def sign_in_page(self, page, email: str, password: str, wait_portal: bool = True):
        """Sign in on /sign-in (supports both live Cognito Input and local mock Select)."""
        page.goto(config.BASE_URL + "/sign-in", wait_until="domcontentloaded")
        page.wait_for_selector("#login-email", timeout=20000)

        tag = page.locator("#login-email").evaluate("el => el.tagName.toLowerCase()")
        if tag == "input":
            page.fill("#login-email", email)
            page.fill("#login-password", password)
        else:
            # Mock mode shadcn SelectTrigger
            page.click("#login-email")
            opt = page.get_by_role("option", name=re.compile(re.escape(email), re.I))
            if opt.count():
                opt.first.click()
            else:
                page.locator("[role=option]", has_text=email).first.click()
            if password:
                page.fill("#login-password", password)

        page.click("button[type=submit]")
        if wait_portal:
            page.wait_for_url(re.compile(r"/cff(/|$)"), timeout=30000)
            self._ready(page)

    def as_role(self, role: str = "Checker", force_relogin: bool = False):
        """Switch active page/context to the given CFF role (Checker, Approver, Admin)."""
        if role not in config.ACCOUNTS:
            raise ValueError(f"Unknown role: {role}")
        email, pwd = self._require_creds(role)

        if force_relogin and role in self._role_sessions:
            try:
                self._role_sessions[role][0].close()
            except Exception:
                pass
            del self._role_sessions[role]

        if role not in self._role_sessions:
            ctx, page = self._create_context()
            try:
                self.sign_in_page(page, email, pwd, wait_portal=True)
            except Exception:
                ctx.close()
                raise
            self._role_sessions[role] = (ctx, page)

        ctx, page = self._role_sessions[role]
        if page.is_closed():
            page = ctx.new_page()
            self._hook(page)
            self._role_sessions[role] = (ctx, page)
        if "/sign-in" in page.url or page.url == "about:blank":
            self.sign_in_page(page, email, pwd, wait_portal=True)

        self.active_role = role
        self.context = ctx
        self.page = page
        return page

    # ---------------- waiting / navigation ---------------- #
    def _ready(self, page, timeout=8000):
        try:
            page.wait_for_load_state("networkidle", timeout=timeout)
        except PWTimeout:
            pass
        try:
            page.wait_for_function(
                "!document.body.innerText.includes('Loading cases...') && "
                "!document.body.innerText.includes('Loading the audit trail...')",
                timeout=timeout,
            )
        except PWTimeout:
            pass
        page.wait_for_timeout(350)

    def ready(self, timeout=8000):
        if self.page:
            self._ready(self.page, timeout)

    def nav(self, href: str):
        """Navigate via sidebar link when visible, else direct goto."""
        p = self.page
        link = p.locator(f"aside a[href='{href}'], nav a[href='{href}']").first
        try:
            if link.count() and link.is_visible():
                link.click()
                p.wait_for_url(re.compile(re.escape(href) + r"(\?.*)?$"), timeout=10000)
                self.ready()
                return
        except Exception:
            pass
        self.goto(href)

    def goto(self, path: str):
        url = path if path.startswith("http") else config.BASE_URL + path
        self.page.goto(url, wait_until="domcontentloaded")
        self.ready()

    # ---------------- text & DOM helpers ---------------- #
    def main_text(self):
        p = self.page
        return p.inner_text("main") if p.locator("main").count() else p.inner_text("body")

    def body_text(self):
        return self.page.inner_text("body")

    def alerts(self, page=None):
        page = page or self.page
        js = """() => {
          const sel = ['[role=alert]','[data-sonner-toast]','[data-slot=toast]','[role=status]',
                       '.text-fail','.text-destructive'];
          const out = new Set();
          for (const s of sel) document.querySelectorAll(s).forEach(e => {
            const t = (e.innerText||'').trim(); if (t && t.length < 300) out.add(t);
          });
          return [...out];
        }"""
        try:
            return page.evaluate(js)
        except PWError:
            return []

    def download(self, click_fn, timeout=30000):
        with self.page.expect_download(timeout=timeout) as d:
            click_fn()
        dl = d.value
        path = self.dl_dir / f"{self.tc_id}_{dl.suggested_filename}"
        dl.save_as(path)
        self.note(f"Downloaded '{dl.suggested_filename}' ({path.stat().st_size} bytes)")
        return path

    # ---------------- evidence & red-box screenshots ---------------- #
    def _norm_marks(self, highlight, default_label="Check this"):
        if highlight is None:
            return []
        if isinstance(highlight, (str, _PWLocator)):
            highlight = [highlight]
        elif isinstance(highlight, tuple) and len(highlight) == 2 and isinstance(highlight[1], str) \
                and not isinstance(highlight[0], tuple):
            highlight = [highlight]
        out = []
        for h in highlight:
            loc, lab = (h if isinstance(h, tuple) else (h, default_label))
            if isinstance(loc, str):
                loc = self.page.locator(loc)
            out.append((loc, lab))
        return out

    def _draw(self, page, marks, banner=None, banner_bg=None):
        items, missing = [], []
        if banner:
            items.append({"banner": banner[:260], "bg": banner_bg})
        _CURRENT["busy"] = True
        try:
            for loc, lab in marks:
                try:
                    el = loc.first
                    if getattr(loc, "page", page) is not page or not el.is_visible():
                        missing.append((loc, lab))
                        continue
                    el.scroll_into_view_if_needed(timeout=1500)
                    bb = el.bounding_box(timeout=1500)
                    if bb and bb["width"] > 0 and bb["height"] > 0:
                        vp = page.viewport_size or {"width": 1440, "height": 900}
                        x0, y0 = max(bb["x"], 4), max(bb["y"], 4)
                        x1 = min(bb["x"] + bb["width"], vp["width"] - 4)
                        y1 = min(bb["y"] + bb["height"], vp["height"] - 4)
                        if x1 <= x0 or y1 <= y0:
                            missing.append((loc, lab))
                            continue
                        items.append(dict(x=x0, y=y0, w=x1 - x0, h=y1 - y0,
                                          label=str(lab)[:140] if lab else ""))
                    else:
                        missing.append((loc, lab))
                except Exception:
                    missing.append((loc, lab))
        finally:
            _CURRENT["busy"] = False
        self._drawn = len([i for i in items if "banner" not in i])
        if items:
            try:
                page.evaluate(_OVERLAY_JS, items)
            except Exception:
                pass
        return missing

    def _clear(self, page):
        try:
            page.evaluate("() => document.querySelectorAll('[data-qa-hl]').forEach(e => e.remove())")
        except Exception:
            pass

    def shot(self, label="step", full=False, page=None, highlight=None, banner=None, banner_bg=None):
        page = page or self.page
        if page is None or page.is_closed():
            return None
        self._shot_n += 1
        safe = re.sub(r"[^A-Za-z0-9_-]+", "_", label)[:40]
        path = self.evid_dir / f"{self.tc_id}_{self._shot_n:02d}_{safe}.png"
        marks = self._norm_marks(highlight)
        drawn = bool(marks or banner)
        self._drawn = 0
        try:
            if drawn:
                self._draw(page, marks, banner, banner_bg)
            page.screenshot(path=str(path), full_page=full)
            self.evidence.append(path)
        except PWError:
            return None
        finally:
            if drawn:
                self._clear(page)
        return path

    def _seen(self, loc):
        sel = _loc_text(loc).strip()
        if sel.lower() in _TOO_WIDE:
            return
        try:
            url = loc.page.url
        except Exception:
            url = ""
        self._urls_seen.add(url)
        self._inspected = [x for x in self._inspected if _loc_text(x[0]) != sel][-5:] + [(loc, url)]

    def _boxable(self, label):
        if len(self._urls_seen) > 1:
            return []
        cur = []
        for loc, url in reversed(self._inspected):
            try:
                if loc.page.url == url:
                    cur.append(loc)
            except Exception:
                pass
        if len(cur) > 1:
            rest = [l for l in cur if not re.search(r"\bh[1-3]\b|heading", _loc_text(l))]
            cur = rest or cur[:1]
        return [(loc, label if i == 0 else "") for i, loc in enumerate(cur[:3])]

    def _pass_check(self, ok_msg, el=None):
        marks = self._norm_marks((el, ok_msg[:110])) if el is not None else self._boxable(ok_msg[:110])
        self._inspected, self._urls_seen = [], set()
        if not marks:
            return
        banner = f"PASS  {self.tc_id}:  {ok_msg[:200]}"
        page = getattr(marks[0][0], "page", self.page)
        path = self.shot("PASS_check", page=page, highlight=marks, banner=banner, banner_bg="#1e7b34")
        if path and self._drawn:
            self._pass_marks, self._pass_shot_path = marks, path
        elif path:
            try:
                path.unlink()
                self.evidence.remove(path)
                self._shot_n -= 1
            except Exception:
                pass

    def final_pass_shot(self):
        summary = "; ".join(self.notes[-3:]) if self.notes else "As expected"
        banner = f"PASS  {self.tc_id}:  {summary[:220]}"
        path = self.shot("final", banner=banner, banner_bg="#1e7b34")
        self.proof = self._pass_shot_path or path
        return path

    def mark(self, target, label="Check failed"):
        self._marks.extend(self._norm_marks((target, label)))

    def failed_shot(self, reason, exc=None):
        if self.page is None or self.page.is_closed():
            return self.evidence[-1] if self.evidence else None
        marks = list(self._marks)
        banner = f"TEST FAILED  {self.tc_id}:  {reason.splitlines()[0][:200]}"
        if not marks and exc is not None and self._last_action is not None:
            loc, act = self._last_action
            marks = [(loc, f"Could not {act} element")]
        missing = self._draw(self.page, marks, None) if marks else []
        if missing:
            banner += "   |   NOT ON PAGE: " + "; ".join(_loc_text(m[0]) for m in missing)[:180]
        self._clear(self.page)
        return self.shot(
            "FAILED",
            highlight=[m for m in marks if m not in missing],
            banner=banner,
            banner_bg="#c00000",
        )

    def note(self, text):
        self.notes.append(text)

    def check(self, cond, ok_msg, fail_msg=None, el=None, el_label=None):
        if not cond:
            if el is not None:
                self.mark(el, el_label or (fail_msg or ok_msg)[:120])
            elif self._inspected and not self._marks:
                self._marks.extend(self._boxable((fail_msg or ok_msg)[:110]))
            raise AssertionError(fail_msg or f"FAILED: {ok_msg}")
        self.notes.append(ok_msg)
        try:
            self._pass_check(ok_msg, el)
        except Exception:
            pass

    def skip(self, reason):
        raise Blocked(reason)

    def recover(self):
        try:
            if self.page and not self.page.is_closed():
                self.page.keyboard.press("Escape")
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Single-test runner
# --------------------------------------------------------------------------- #
def run_one(c: Ctx, tc_id: str):
    fn = REGISTRY.get(tc_id)
    c.tc_id, c.evidence, c.notes, c._shot_n = tc_id, [], [], 0
    c._marks, c._last_action = [], None
    c._inspected, c._pass_marks, c._pass_shot_path, c.proof = [], [], None, None
    c._urls_seen = set()
    c.net_errors, c.console_errors = [], []
    t0 = time.time()
    status, actual, remark = "Not Run", "", ""
    if fn is None:
        return dict(id=tc_id, status="Not Run", actual="No automation implemented for this scenario.",
                    remark="", evidence=[], proof="", seconds=0.0)
    try:
        ret = fn(c)
        status = "Pass"
        actual = " | ".join(c.notes) if c.notes else (ret or "As expected.")
        if isinstance(ret, str) and c.notes:
            actual = ret + " | " + actual
        c.final_pass_shot()
    except Blocked as e:
        status, actual = "Blocked", str(e)
        c.proof = c.shot("blocked", banner=f"BLOCKED  {tc_id}:  {str(e)[:200]}", banner_bg="#7f6000")
    except AssertionError as e:
        status = "Fail"
        al = [a for a in c.alerts() if a] if c.page and not c.page.is_closed() else []
        actual = str(e)
        if al:
            actual += "  [On-screen: " + " / ".join(al[:4]) + "]"
        if c.notes:
            actual += "  [Before failure: " + " | ".join(c.notes[-4:]) + "]"
        c.proof = c.failed_shot(str(e))
    except Exception as e:
        status = "Fail"
        tb = traceback.format_exc().strip().splitlines()
        actual = f"Automation/UI error: {type(e).__name__}: {str(e).splitlines()[0][:280]}"
        remark = " ".join(tb[-3:])[:500]
        c.proof = c.failed_shot(f"Script error: {type(e).__name__}: {str(e).splitlines()[0][:150]}", exc=e)

    if status == "Fail" and (c.net_errors or c.console_errors):
        remark = (remark + " | " if remark else "") + "; ".join((c.net_errors + c.console_errors)[:4])

    c.recover()
    ev = [p for p in c.evidence if p is not None]
    proof = c.proof if c.proof in ev else (ev[-1] if ev else None)
    if proof is not None:
        ev = [p for p in ev if p != proof] + [proof]
    return dict(
        id=tc_id,
        status=status,
        actual=actual[:1800],
        remark=remark[:900],
        evidence=[str(p) for p in ev],
        proof=str(proof) if proof else "",
        seconds=round(time.time() - t0, 1),
    )
