#!/usr/bin/env python3
"""Great Eastern CFF Review POC — Automated End-to-End Playwright Test Runner.

Mirrors the denis-asia-testing framework: runs all 56 POC scenarios across 12 modules,
captures annotated red-box / green-banner screenshots, and fills Internal_Test_Cases_GE_CFF_POC_V1.2.xlsx.

Examples
--------
    python automation/run_tests.py --list
    python automation/run_tests.py --only TC-LOG TC-CR1 --headless
    python automation/run_tests.py --headless --slow-mo 0
    python automation/run_tests.py --mock --base-url http://localhost:5173 --only TC-LOG TC-CR1
    python automation/run_tests.py --skip-uploads --only TC-LST TC-ADM TC-CR1
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import sync_playwright

import cff_flow
import config
import core
import prepare_test_data
import report


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", metavar="ID_PREFIX",
                    help="Run only scenarios whose ID starts with any prefix (e.g. TC-LOG TC-CR1 TC-CHK-01)")
    ap.add_argument("--module", nargs="+", metavar="MOD",
                    help="Run only modules whose sheet name contains this substring (e.g. '01 Login' 'CR1')")
    ap.add_argument("--skip-uploads", action="store_true",
                    help="Do not upload new PDFs/images (reuses existing cases on Master List or marks upload tests Blocked)")
    ap.add_argument("--mock", action="store_true",
                    help="Target local Vite mock mode (e.g. --base-url http://localhost:5173 --mock); no AWS password needed")
    ap.add_argument("--base-url", default=None,
                    help=f"Override portal URL (default: {config.BASE_URL})")
    ap.add_argument("--run-tag", default=None,
                    help="Custom suffix for staged upload filenames (default: YYYYMMDD_HHMMSS)")
    ap.add_argument("--stop-on-fail", action="store_true",
                    help="Stop at the first failed scenario")
    ap.add_argument("--browser", default="chromium", choices=["chromium", "firefox", "webkit"])
    ap.add_argument("--headless", action="store_true",
                    help="Run browser headless (default: visible window so you can watch the run)")
    ap.add_argument("--slow-mo", type=int, default=150,
                    help="Slow Playwright actions by N ms (default 150, use 0 for full speed)")
    ap.add_argument("--timeout", type=int, default=config.UPLOAD_TIMEOUT_SEC,
                    help=f"Seconds to wait for Bedrock form extraction (default {config.UPLOAD_TIMEOUT_SEC})")
    ap.add_argument("--list", action="store_true",
                    help="Print all 56 scenarios and exit without launching a browser")
    return ap.parse_args()


def _order_ids(ids):
    """Adjust execution order where two scenarios share a case state (e.g. TC-CHR-04 before TC-CHR-03,
    TC-APR-04/03 before TC-APR-01/02, and TC-CR2-01..05 before cases are confirmed/locked)."""
    ordered = list(ids)

    def move_before(target, anchor):
        if target in ordered and anchor in ordered:
            if ordered.index(target) > ordered.index(anchor):
                ordered.remove(target)
                ordered.insert(ordered.index(anchor), target)

    # Test empty-comment guard BEFORE confirming the case
    move_before("TC-CHR-04", "TC-CHR-03")
    # Test read-only checks on Waiting Approval case BEFORE Approver approves/rejects it
    move_before("TC-APR-04", "TC-APR-01")
    move_before("TC-APR-03", "TC-APR-01")
    return ordered


def main():
    args = parse_args()
    if args.base_url:
        config.BASE_URL = args.base_url.rstrip("/")
    config.UPLOAD_TIMEOUT_SEC = args.timeout

    # Import all 12 test modules so decorators populate core.REGISTRY
    import tests  # noqa: F401

    scenarios = report.load_scenarios()

    if args.list:
        print(f"Workbook: {config.SCENARIO_FILE} ({len(scenarios)} scenarios)\n")
        for tid, sc in scenarios.items():
            reg = "AUTO" if tid in core.REGISTRY else "NONE"
            print(f"  {tid:<11} [{reg}]  {sc['module']:<24}  {sc['title']}")
        return 0

    # Ensure crafted test data exists locally
    prepare_test_data.prepare_all(force=False)

    ids = list(scenarios.keys())
    if args.only:
        ids = [i for i in ids if any(i.startswith(p) for p in args.only)]
    if args.module:
        ids = [i for i in ids if any(m.lower() in scenarios[i]["module"].lower() for m in args.module)]
    ids = _order_ids(ids)

    started = datetime.now()
    run_tag = args.run_tag or started.strftime("%Y%m%d_%H%M%S")
    outdir = config.RESULTS_DIR / f"run_{started.strftime('%Y%m%d_%H%M%S')}"
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"Portal     : {config.BASE_URL} {'(MOCK MODE)' if args.mock else '(LIVE)'}")
    print(f"Run folder : {outdir}")
    print(f"Scenarios  : {len(ids)} of {len(scenarios)}")
    print(f"Run tag    : {run_tag}\n")

    results = []
    stopped = None
    t0 = time.time()

    with sync_playwright() as pw:
        launch_kwargs = dict(headless=args.headless, slow_mo=args.slow_mo)
        if args.browser == "chromium" and os.environ.get("CHROMIUM_PATH"):
            launch_kwargs["executable_path"] = os.environ["CHROMIUM_PATH"]
            launch_kwargs["args"] = ["--no-sandbox"]

        browser = getattr(pw, args.browser).launch(**launch_kwargs)
        c = core.Ctx(browser, args, outdir, run_tag=run_tag)
        c.pw = pw

        try:
            for n, tid in enumerate(ids, 1):
                r = core.run_one(c, tid)
                results.append(r)
                tag = {"Pass": "PASS", "Fail": "FAIL", "Blocked": "BLOCK", "Not Run": "SKIP"}[r["status"]]
                print(f"[{n:2}/{len(ids)}] {tid:<11} {tag:<5} {r['seconds']:>5.1f}s  {scenarios[tid]['title'][:58]}")
                if r["status"] in ("Fail", "Blocked"):
                    print(f"           -> {r['actual'][:200]}")
                (outdir / "results.json").write_text(json.dumps(results, default=str, indent=2), encoding="utf-8")
                if r["status"] == "Fail" and args.stop_on_fail:
                    stopped = tid
                    print(f"\n!! STOPPED at first failure ({tid}). Remove --stop-on-fail to run all scenarios.")
                    break
        except KeyboardInterrupt:
            print("\nInterrupted — writing partial Excel report ...")
        finally:
            # Always perform CR1 housekeeping if rules were touched during the run
            if c.state.get("rules_modified"):
                print("Housekeeping: restoring default review rules (P/I=30, FNA=110)...")
                cff_flow.reset_default_rules(c)
            done = {r["id"] for r in results}
            for tid in ids:
                if tid not in done:
                    msg = f"Not executed: stopped after {stopped}." if stopped else "Run interrupted before this scenario."
                    results.append(dict(id=tid, status="Not Run", actual=msg, remark="", evidence=[], proof="", seconds=0.0))
            c.close_all()
            browser.close()

    # Fill remaining scenarios outside --only/--module as Not Run
    for tid in scenarios:
        if tid not in {r["id"] for r in results}:
            results.append(dict(
                id=tid, status="Not Run", actual="Not selected for this run (--only / --module).",
                remark="", evidence=[], proof="", seconds=0.0,
            ))

    # Preserve workbook order
    order_map = {tid: idx for idx, tid in enumerate(scenarios.keys())}
    results.sort(key=lambda r: order_map.get(r["id"], 999))

    info = {
        "started": started,
        "duration_sec": time.time() - t0,
        "tester": config.TESTER_NAME,
        "browser": args.browser,
        "base_url": config.BASE_URL,
        "sample_results": c.state.get("sample_results", {}),
    }
    xlsx = report.write_report(results, scenarios, outdir, info)
    md = report.write_analysis_report(results, scenarios, outdir, info, xlsx)

    cnt = {k: sum(1 for r in results if r["status"] == k) for k in ("Pass", "Fail", "Blocked", "Not Run")}
    print("\n" + "=" * 68)
    print(f"PASS {cnt['Pass']}   FAIL {cnt['Fail']}   BLOCKED {cnt['Blocked']}   NOT RUN {cnt['Not Run']}   TOTAL {len(results)}")
    print(f"Excel report : {xlsx}")
    print(f"Analysis MD  : {md}")
    print(f"JSON results : {outdir / 'results.json'}")
    print("=" * 68)
    return 1 if cnt["Fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
