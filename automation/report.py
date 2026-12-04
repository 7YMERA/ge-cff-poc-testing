"""Excel report writer for GE CFF Review POC (Internal_Test_Cases_GE_CFF_POC_V1.2.xlsx).

Preserves every live formula in Executive Summary, Sample Case Results, Issue Register,
Run Log, and all 12 module sheets, fills results/evidence hyperlinks, and adds an
Evidence Gallery sheet with embedded screenshot thumbnails.
"""
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image

import config

FILL = {"Pass": "C6EFCE", "Fail": "FFC7CE", "Blocked": "FFEB9C", "Not Run": "D9D9D9"}
FONT = {"Pass": "006100", "Fail": "9C0006", "Blocked": "7F6000", "Not Run": "404040"}
THIN = Side(style="thin", color="BBBBBB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

NON_MODULE_SHEETS = {
    "Executive Summary",
    "Sample Case Results",
    "Issue Register",
    "Run Log",
    "Change Log",
    "Evidence Gallery",
}


def load_scenarios(xlsx_path: Path = None) -> OrderedDict:
    path = Path(xlsx_path or config.SCENARIO_FILE)
    wb = openpyxl.load_workbook(path, data_only=True)
    out = OrderedDict()
    for ws in wb.worksheets:
        if ws.title in NON_MODULE_SHEETS:
            continue
        for r in ws.iter_rows(min_row=3, values_only=True):
            if r and r[0] and str(r[0]).startswith("TC-"):
                out[str(r[0]).strip()] = {
                    "id": str(r[0]).strip(),
                    "module": ws.title,
                    "title": r[1] or "",
                    "type": r[2] or "",
                    "pre": r[3] or "",
                    "steps": r[4] or "",
                    "expected": r[5] or "",
                    "priority": r[6] or "",
                    "existing_remark": r[11] or "",
                    "frs": r[12] or "",
                }
    return out


def _thumb(path: Path, outdir: Path, width=480) -> Path:
    tdir = outdir / "thumbs"
    tdir.mkdir(exist_ok=True)
    dst = tdir / path.name
    if not dst.exists():
        im = Image.open(path).convert("RGB")
        h = int(im.height * width / im.width)
        im.resize((width, h)).save(dst, "PNG", optimize=True)
    return dst


def _style_status(cell, status: str):
    cell.fill = PatternFill("solid", fgColor=FILL.get(status, "FFFFFF"))
    cell.font = Font(bold=True, color=FONT.get(status, "000000"))
    cell.alignment = Alignment(horizontal="center", vertical="top")


def write_report(results, scenarios, outdir: Path, info: dict) -> Path:
    ts = info["started"].strftime("%Y%m%d_%H%M%S")
    xlsx = outdir / f"Test_Result_GE_CFF_POC_{ts}.xlsx"
    shutil.copy2(config.SCENARIO_FILE, xlsx)
    wb = openpyxl.load_workbook(xlsx)

    by_id = {r["id"]: r for r in results}
    tester = info["tester"]
    date_s = info["started"].strftime("%d %b %Y %H:%M")
    date_short = info["started"].strftime("%d %b %Y")

    # 1) Update Executive Summary subtitle (row 2) — leave all live formulas untouched!
    if "Executive Summary" in wb.sheetnames:
        es = wb["Executive Summary"]
        es["A2"] = (
            f"FRS V1.0 (rev. 3 Dec 2026, SOW POC-MY-26028 with CR #1 and CR #2)  ·  "
            f"Portal {info['base_url']}  ·  Automated run {date_s} by {tester}"
        )

    # 2) Fill all 12 module sheets (columns H=8, I=9, J=10, K=11, L=12, N=14)
    for ws in wb.worksheets:
        if ws.title in NON_MODULE_SHEETS:
            continue
        for row in range(3, ws.max_row + 1):
            tid = ws.cell(row, 1).value
            if not tid:
                continue
            r = by_id.get(str(tid).strip())
            if not r:
                continue
            ws.cell(row, 8, r["status"])
            _style_status(ws.cell(row, 8), r["status"])

            ws.cell(row, 9, r["actual"])
            ws.cell(row, 9).alignment = Alignment(wrap_text=True, vertical="top")

            if r["status"] != "Not Run":
                ws.cell(row, 10, tester)
                ws.cell(row, 11, date_short)

            if r["remark"]:
                existing = ws.cell(row, 12).value
                combined = f"{existing} | {r['remark']}" if existing and r["remark"] not in str(existing) else r["remark"]
                ws.cell(row, 12, combined[:1000])
                ws.cell(row, 12).alignment = Alignment(wrap_text=True, vertical="top")

            proof_str = r.get("proof") or (r["evidence"][-1] if r.get("evidence") else "")
            if proof_str:
                p = Path(proof_str)
                try:
                    rel = str(p.relative_to(outdir))
                except ValueError:
                    rel = p.name
                cell_ev = ws.cell(row, 14, rel)
                cell_ev.hyperlink = rel
                cell_ev.font = Font(color="0563C1", underline="single")

    # 3) Populate Issue Register for all Fail and Blocked scenarios (preserve Col D live formula!)
    if "Issue Register" in wb.sheetnames:
        ir = wb["Issue Register"]
        issues = [r for r in results if r["status"] in ("Fail", "Blocked")]
        row_idx = 5
        for r in issues:
            sc = scenarios.get(r["id"], {})
            ir.cell(row_idx, 1, r["id"])
            ir.cell(row_idx, 2, sc.get("module", ""))
            ir.cell(row_idx, 3, sc.get("title", ""))
            # Col 4 (D) holds live INDEX/MATCH formula — DO NOT OVERWRITE
            ir.cell(row_idx, 5, "SOW / FRS gap or defect" if r["status"] == "Fail" else "Execution blocker")
            ir.cell(row_idx, 6, sc.get("priority", ""))
            ir.cell(row_idx, 7, r["actual"])
            ir.cell(row_idx, 7).alignment = Alignment(wrap_text=True, vertical="top")
            ir.cell(row_idx, 8, "Review evidence screenshot & triage with dev team" if r["status"] == "Fail" else "Resolve precondition / rerun")
            ir.cell(row_idx, 12, r.get("remark", ""))
            row_idx += 1

    # 4) Populate Run Log (preserve Col G live Total formula!)
    if "Run Log" in wb.sheetnames:
        rl = wb["Run Log"]
        counts = {k: sum(1 for r in results if r["status"] == k) for k in ("Pass", "Fail", "Blocked", "Not Run")}
        # Find first empty row from row 4
        target_row = 4
        for rr in range(4, rl.max_row + 2):
            if rl.cell(rr, 1).value in (None, ""):
                target_row = rr
                break
        rl.cell(target_row, 1, date_s)
        rl.cell(target_row, 2, tester)
        rl.cell(target_row, 3, counts["Pass"])
        rl.cell(target_row, 4, counts["Fail"])
        rl.cell(target_row, 5, counts["Blocked"])
        rl.cell(target_row, 6, counts["Not Run"])
        # Col 7 (G) holds live SUM formula — DO NOT OVERWRITE
        rl.cell(target_row, 8, info["base_url"])
        rl.cell(target_row, 9, f"Automated Playwright ({info['browser']}), {round(info['duration_sec'] / 60, 1)} min")

    # 5) Populate Sample Case Results (Row 5 = TD-MPOS, preserve Col F, I, L, M live formulas!)
    sample_data = info.get("sample_results") or {}
    if "Sample Case Results" in wb.sheetnames and "TD-MPOS" in sample_data:
        sr = wb["Sample Case Results"]
        m = sample_data["TD-MPOS"]
        if m.get("fields_specified") is not None:
            sr.cell(5, 4, m["fields_specified"])
        if m.get("fields_correct") is not None:
            sr.cell(5, 5, m["fields_correct"])
        if m.get("ai_verdict"):
            sr.cell(5, 7, m["ai_verdict"])
        if isinstance(m.get("uploaded_at"), datetime):
            sr.cell(5, 10, m["uploaded_at"])
            sr.cell(5, 10).number_format = "hh:mm:ss"
        if isinstance(m.get("results_at"), datetime):
            sr.cell(5, 11, m["results_at"])
            sr.cell(5, 11).number_format = "hh:mm:ss"

    # 6) Add Evidence Gallery sheet with embedded screenshots (Fails first, then Blocked, then Pass)
    ev = wb.create_sheet("Evidence Gallery")
    heads = ["Test Case ID", "Module", "Status", "Scenario", "Actual Result", "Proof Screenshot", "Step Screenshot"]
    for j, h in enumerate(heads, 1):
        c = ev.cell(1, j, h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3864")
    widths = [14, 24, 11, 34, 52, 68, 68]
    for j, w in enumerate(widths, 1):
        ev.column_dimensions[get_column_letter(j)].width = w

    priority_order = {"Fail": 0, "Blocked": 1, "Pass": 2, "Not Run": 3}
    ordered = sorted(results, key=lambda x: (priority_order.get(x["status"], 9), x["id"]))
    row = 1
    for x in ordered:
        shots = [Path(p) for p in x.get("evidence", []) if Path(p).exists()]
        if not shots:
            continue
        pick = [shots[-1]] + ([shots[0]] if len(shots) > 1 else [])
        sc = scenarios.get(x["id"], {})
        row += 1
        ev.cell(row, 1, x["id"])
        ev.cell(row, 2, sc.get("module", ""))
        ev.cell(row, 3, x["status"])
        _style_status(ev.cell(row, 3), x["status"])
        ev.cell(row, 4, sc.get("title", "")).alignment = Alignment(wrap_text=True, vertical="top")
        ev.cell(row, 5, x["actual"]).alignment = Alignment(wrap_text=True, vertical="top")
        ev.row_dimensions[row].height = 220
        for k, p in enumerate(pick):
            try:
                t = _thumb(p, outdir)
                img = XLImage(str(t))
                ev.add_image(img, f"{get_column_letter(6 + k)}{row}")
            except Exception:
                pass
    ev.freeze_panes = "A2"

    wb.save(xlsx)
    return xlsx


def write_analysis_report(results, scenarios, outdir: Path, info: dict, xlsx_path: Path) -> Path:
    """Generate a shareable Markdown analysis report (ANALYSIS_REPORT.md) per run,
    similar to denis-asia-testing's FINAL_REPORT.md."""
    md_path = outdir / "ANALYSIS_REPORT.md"
    counts = {k: sum(1 for r in results if r["status"] == k) for k in ("Pass", "Fail", "Blocked", "Not Run")}
    total = len(results)
    executed = counts["Pass"] + counts["Fail"]
    exec_pct = (executed / total * 100) if total else 0.0
    pass_pct = (counts["Pass"] / executed * 100) if executed else 0.0
    overall_pct = (counts["Pass"] / total * 100) if total else 0.0

    health = "NOT STARTED" if executed == 0 else ("GREEN" if counts["Fail"] == 0 else "AMBER")
    date_s = info["started"].strftime("%d %b %Y %H:%M")

    lines = [
        f"# Great Eastern CFF Review POC — Automated Test Analysis ({date_s})",
        "",
        f"- **Portal**: {info['base_url']}",
        f"- **Tester**: {info['tester']} ({info['browser']}, {round(info['duration_sec'] / 60, 1)} min)",
        f"- **Workbook**: `{xlsx_path.name}`",
        f"- **Overall Health**: **{health}** — **{counts['Pass']} Pass**, **{counts['Fail']} Fail**, "
        f"**{counts['Blocked']} Blocked**, **{counts['Not Run']} Not Run** (Total: {total}; "
        f"{exec_pct:.1f}% executed; {pass_pct:.1f}% pass rate of executed / {overall_pct:.1f}% of total)",
        "",
        "## Results by Module",
        "",
        "| Module | Total | Pass | Fail | Blocked | Not Run | % Pass (Exec) | Health |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]

    by_id = {r["id"]: r for r in results}
    mods = OrderedDict()
    for tid, sc in scenarios.items():
        mods.setdefault(sc["module"], []).append(by_id[tid])

    for mod, rs in mods.items():
        mc = {k: sum(1 for r in rs if r["status"] == k) for k in ("Pass", "Fail", "Blocked", "Not Run")}
        m_exec = mc["Pass"] + mc["Fail"]
        m_pct = f"{(mc['Pass'] / m_exec * 100):.0f}%" if m_exec else "—"
        m_health = "Attention" if mc["Fail"] else ("Not started" if mc["Not Run"] == len(rs) else ("Partial" if mc["Blocked"] or mc["Not Run"] else "Clear"))
        lines.append(f"| {mod} | {len(rs)} | {mc['Pass']} | {mc['Fail']} | {mc['Blocked']} | {mc['Not Run']} | {m_pct} | {m_health} |")

    # SOW Success Criteria section
    sr = (info.get("sample_results") or {}).get("TD-MPOS")
    lines.extend(["", "## SOW Success Criteria (TD-MPOS Sample)"])
    if sr:
        fs, fc = sr.get("fields_specified"), sr.get("fields_correct")
        acc = f"{fc}/{fs} ({fc / fs * 100:.1f}%)" if fs and fc is not None else "Not measured this run"
        t_up, t_res = sr.get("uploaded_at"), sr.get("results_at")
        if isinstance(t_up, datetime) and isinstance(t_res, datetime):
            mins = round((t_res - t_up).total_seconds() / 60.0, 2)
            sla = f"{mins} min ({'Within 10 min' if mins <= 10 else 'EXCEEDS 10 min'})"
        else:
            sla = "Not measured this run"
        lines.extend([
            f"- **Field-level extraction accuracy** (target >= 85%): {acc}",
            f"- **AI Verdict**: {sr.get('ai_verdict') or 'Not measured this run'}",
            f"- **Processing time** (target <= 10 min): {sla}",
        ])
    else:
        lines.append("- Not executed in this run (run `TC-UPL-02`, `TC-EXT-01`, `TC-E2E-03` without `--skip-uploads` to record SOW timings and accuracy).")

    # Categorise failures: SOW/FRS Gaps vs Functional Defects
    fails = [r for r in results if r["status"] == "Fail"]
    sow_gaps = [r for r in fails if "SOW/FRS gap" in r["actual"] or "gap:" in r["actual"]]
    defects = [r for r in fails if r not in sow_gaps]

    lines.extend(["", f"## Failures & Root-Cause Analysis ({len(fails)} total)"])
    if not fails:
        lines.append("No failed scenarios in this run.")
    else:
        def _fmt_fail_group(heading, items):
            if not items:
                return
            lines.extend(["", f"### {heading} ({len(items)})", ""])
            for i, r in enumerate(items, 1):
                sc = scenarios.get(r["id"], {})
                frs = f" (`{sc['frs']}`)" if sc.get("frs") else ""
                proof = r.get("proof") or (r["evidence"][-1] if r.get("evidence") else "")
                ev_str = ""
                if proof:
                    p_obj = Path(proof)
                    try:
                        rel = str(p_obj.relative_to(outdir)).replace("\\", "/")
                    except ValueError:
                        rel = f"evidence/{p_obj.name}"
                    ev_str = f"[{rel}]({rel})"
                lines.append(f"{i}. **{r['id']}** — *{sc.get('title', '')}*{frs} [{sc.get('priority', '')}]")
                lines.append(f"   - **Observed**: {r['actual']}")
                if r.get("remark"):
                    lines.append(f"   - **Diagnostics**: {r['remark']}")
                if ev_str:
                    lines.append(f"   - **Screenshot**: {ev_str}")

        _fmt_fail_group("SOW / FRS Gaps (Not Yet Implemented in Portal)", sow_gaps)
        _fmt_fail_group("Functional / Extraction / Script Defects", defects)

    # Blocked scenarios
    blocked = [r for r in results if r["status"] == "Blocked"]
    if blocked:
        lines.extend(["", f"## Blocked Scenarios ({len(blocked)})", ""])
        for r in blocked:
            sc = scenarios.get(r["id"], {})
            lines.append(f"- **{r['id']}** (*{sc.get('title', '')}*): {r['actual']}")

    # Passed highlights
    passed = [r for r in results if r["status"] == "Pass"]
    if passed:
        lines.extend(["", f"## Passed Scenarios ({len(passed)})", ""])
        for r in passed:
            sc = scenarios.get(r["id"], {})
            lines.append(f"- **{r['id']}** ({r['seconds']}s) — {sc.get('title', '')}: {r['actual'][:220]}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md_path
