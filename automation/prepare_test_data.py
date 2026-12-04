#!/usr/bin/env python3
"""Generate purpose-built CFF test data files into test-data/crafted/.

Produces:
- TD-CFF-01.pdf .. TD-CFF-10.pdf   (matching the Executive Summary test-data table)
- TD-CFF-01.quotation.pdf          (matching quotation for TD-CFF-01 E2E flow)
- CFF-2004-blank-benefit.quotation.pdf (Benefit Amount blanked for TC-CR2-05)
- TD-MPOS.png, TD-MPOS.jpg, TD-MPOS.tiff (image formats for TC-UPL-03)
- TD-QUOTATION.tiff                (TIFF quotation for TC-UPL-05)
- TD-BLANK.pdf                     (blank/unreadable PDF for TC-EXT-04)
- TD-UNSUPPORTED.docx              (unsupported Word file for TC-UPL-07)
- TD-SAMPLE.csv                    (CSV form for TC-UPL-04)
- TD-MASTER-LISTING.xlsx           (Master Listing Excel for TC-UPL-01)

Run standalone:
    python automation/prepare_test_data.py
"""
import io
import textwrap
from pathlib import Path

import docx
import openpyxl
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import config


class _Page:
    def __init__(self, c, head=None):
        self.c = c
        self.y = A4[1] - 46
        if head:
            self.line(head, 9, gap=14)

    def line(self, txt, size=10, bold=False, gap=15, x=48):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        for part in textwrap.wrap(str(txt), width=98) or [""]:
            if self.y < 52:
                self.c.showPage()
                self.y = A4[1] - 46
                self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
            self.c.drawString(x, self.y, part)
            self.y -= gap

    def gap(self, n=8):
        self.y -= n


def _rm(val):
    return f"{val:,.2f}"


# --------------------------------------------------------------------------- #
# TD-CFF-01 to TD-CFF-10 specifications from Executive Summary
# --------------------------------------------------------------------------- #
TD_FORMS = [
    {
        "id": "TD-CFF-01",
        "client": "Tan Wei Ming (TD-CFF-01)",
        "nric": "840112-14-5001",
        "agent_code": "A0101",
        "agent_name": "Agent Lim Siew Lan",
        "policy_no": "POL-TD01",
        "income": 100000,
        "life_priority": "Medical / HealthCare",
        "needs": "Medical / HealthCare — hospitalisation and surgical coverage for self and family.",
        "shortfall": 200000,
        "sum_assured": 200000,          # FNA = 100% (OK)
        "plan_code": "MED1",
        "plan_name": "Great MediCare One Medical Card",
        "annualised_premium": 20000,    # P/I = 20% (OK)
        "premium": 20000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM20,000) is within 30% of Annual Earned Income (RM100,000). No exception.",
        "fna_section": "Total recommended sum assured (RM200,000) is 100% of FNA shortfall (RM200,000) — within 110%. No exception.",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-02",
        "client": "Ahmad Faizal (TD-CFF-02)",
        "nric": "850214-10-5002",
        "agent_code": "A0102",
        "agent_name": "Agent Nurul Huda",
        "policy_no": "POL-TD02",
        "income": 60000,
        "life_priority": "Savings & Investment",
        "needs": "Savings & Investment — long-term wealth accumulation.",
        "shortfall": None,
        "sum_assured": 20000,
        "plan_code": "SIP3",
        "plan_name": "SmartInvest Premier 3 (SIP3)",
        "annualised_premium": 21000,    # P/I = 35% (over 30%, NO reason -> Not OK)
        "premium": 21000.00,
        "frequency": "YEARLY",
        "pi_section": "Section M left blank. No reason provided for Premium / Income ratio exceeding 30%.",
        "fna_section": "Savings & Investment: no FNA component (Not applicable).",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-03",
        "client": "Chong Mei Ling (TD-CFF-03)",
        "nric": "860318-08-5003",
        "agent_code": "A0103",
        "agent_name": "Agent David Raj",
        "policy_no": "POL-TD03",
        "income": 60000,
        "life_priority": "Savings & Investment",
        "needs": "Savings & Investment — disciplined medium-term savings.",
        "shortfall": None,
        "sum_assured": 20000,
        "plan_code": "SIP3",
        "plan_name": "SmartInvest Premier 3 (SIP3)",
        "annualised_premium": 21000,    # P/I = 35% WITH reason -> OK
        "premium": 21000.00,
        "frequency": "YEARLY",
        "pi_section": (
            "I am aware that the total annualised premium of plan(s) selected (RM21,000) exceeds 30% of Annual Earned "
            "Income (RM60,000) and I am willing to proceed.\n"
            "Selected Reason: Premium paid by family members / spouse (annual contribution RM24,000)."
        ),
        "fna_section": "Savings & Investment: no FNA component (Not applicable).",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-04",
        "client": "Siti Aisyah (TD-CFF-04)",
        "nric": "870420-14-5004",
        "agent_code": "A0104",
        "agent_name": "Agent Kevin Tan",
        "policy_no": "POL-TD04",
        "income": 50000,
        "life_priority": "Savings & Investment",
        "needs": "Savings & Investment — building investment portfolio.",
        "shortfall": None,
        "sum_assured": 15000,
        "plan_code": "SIP3",
        "plan_name": "SmartInvest Premier 3 (SIP3)",
        "annualised_premium": 20000,    # P/I = 40%, Others with EMPTY text -> Not OK
        "premium": 20000.00,
        "frequency": "YEARLY",
        "pi_section": (
            "I am aware that the total annualised premium of plan(s) selected (RM20,000) exceeds 30% of Annual Earned "
            "Income (RM50,000).\n"
            "Selected Reason: [X] Others (Please specify): ________________________ (left empty, no text provided)."
        ),
        "fna_section": "Savings & Investment: no FNA component (Not applicable).",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-05",
        "client": "Rajesh Kumar (TD-CFF-05)",
        "nric": "820525-05-5005",
        "agent_code": "A0105",
        "agent_name": "Agent Sharon Lee",
        "policy_no": "POL-TD05",
        "income": 120000,
        "life_priority": "Debt Cancellation",
        "needs": "Debt Cancellation — cover housing mortgage and personal liabilities.",
        "shortfall": 500000,
        "sum_assured": 600000,          # FNA = 120%, NO reason -> Not OK
        "plan_code": "DEB1",
        "plan_name": "DebtShield Mortgage Protection Plan",
        "annualised_premium": 6000,     # P/I = 5% (OK)
        "premium": 6000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM6,000) is 5% of Annual Earned Income (RM120,000) — within 30%. No exception.",
        "fna_section": "Total recommended sum assured (RM600,000) exceeds 110% of FNA shortfall (RM500,000). FNA exception reason left blank (none provided).",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-06",
        "client": "Lim Boon Hock (TD-CFF-06)",
        "nric": "780610-07-5006",
        "agent_code": "A0106",
        "agent_name": "Agent Mei Yee",
        "policy_no": "POL-TD06",
        "income": 150000,
        "life_priority": "Legacy Planning",
        "needs": "Legacy Planning — estate distribution and wealth transfer to heirs.",
        "shortfall": 500000,
        "sum_assured": 600000,          # FNA = 120% WITH reason -> OK
        "plan_code": "LEG1",
        "plan_name": "Great Legacy One Estate Plan",
        "annualised_premium": 12000,    # P/I = 8% (OK)
        "premium": 12000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM12,000) is 8% of Annual Earned Income (RM150,000) — within 30%. No exception.",
        "fna_section": (
            "I am aware that the total recommended sum assured (RM600,000) exceeds 110% of the FNA shortfall (RM500,000).\n"
            "FNA Exception Reason: Client requested additional buffer to cover expected future estate growth and inflation."
        ),
        "pad_match": True,
    },
    {
        "id": "TD-CFF-07",
        "client": "Nurul Izzah (TD-CFF-07)",
        "nric": "890712-10-5007",
        "agent_code": "A0107",
        "agent_name": "Agent Jason Wong",
        "policy_no": "POL-TD07",
        "income": 100000,
        "life_priority": "Medical / HealthCare",
        "needs": "Medical / HealthCare — comprehensive hospitalisation and medical card protection.",
        "shortfall": 100000,
        "sum_assured": 100000,          # FNA = 100% (OK)
        "plan_code": "ENDW1",
        "plan_name": "Great Endowment Savings Plan (fixed maturity endowment, no medical card)",
        "annualised_premium": 12000,    # P/I = 12% (OK)
        "premium": 12000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM12,000) is 12% of Annual Earned Income — within 30%. No exception.",
        "fna_section": "Total recommended sum assured (RM100,000) is 100% of FNA shortfall (RM100,000) — within 110%.",
        "pad_match": False,
        "pad_reason": "",
        "pad_statement": "",
        "pad_justification": "",
    },
    {
        "id": "TD-CFF-08",
        "client": "Daniel Ong (TD-CFF-08)",
        "nric": "880815-14-5008",
        "agent_code": "A0108",
        "agent_name": "Agent Grace Chia",
        "policy_no": "POL-TD08",
        "income": 100000,
        "life_priority": "Medical / HealthCare",
        "needs": "Medical / HealthCare — hospitalisation and medical coverage.",
        "shortfall": 100000,
        "sum_assured": 100000,          # FNA = 100% (OK)
        "plan_code": "ENDW1",
        "plan_name": "Great Endowment Savings Plan (endowment savings plan, no medical rider)",
        "annualised_premium": 12000,    # P/I = 12% (OK)
        "premium": 12000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM12,000) is 12% of Annual Earned Income — within 30%. No exception.",
        "fna_section": "Total recommended sum assured (RM100,000) is 100% of FNA shortfall (RM100,000) — within 110%.",
        "pad_match": False,
        "pad_reason": "Client already enjoys comprehensive employer group medical coverage and requested a guaranteed savings endowment instead.",
        "pad_statement": "Explained that the Great Endowment Savings Plan does not provide hospitalisation reimbursement or surgical coverage unlike a standalone medical card, and that medical expenses will rely on the client's existing corporate GHS policy.",
        "pad_justification": "Client confirmed in writing that corporate medical limits (RM250,000/year) are sufficient for current medical needs and prioritised guaranteed maturity cash value for medium-term goals.",
    },
    {
        "id": "TD-CFF-09",
        "client": "Farah Nadia (TD-CFF-09)",
        "nric": "900909-14-5009",
        "agent_code": "A0109",
        "agent_name": "Agent Alex Yap",
        "policy_no": "POL-TD09",
        "income": 100000,
        "life_priority": "Savings & Investment",
        "needs": "Savings & Investment — long-term investment growth.",
        "shortfall": None,
        "sum_assured": 30000,
        "plan_code": "SIP3",
        "plan_name": "SmartInvest Premier 3 (SIP3)",
        "annualised_premium": 30000,    # P/I = EXACTLY 30.0% -> OK
        "premium": 30000.00,
        "frequency": "YEARLY",
        "pi_section": "Total annualised premium (RM30,000) is exactly 30.0% of Annual Earned Income (RM100,000). Within 30% limit; no exception.",
        "fna_section": "Savings & Investment: no FNA component (Not applicable).",
        "pad_match": True,
    },
    {
        "id": "TD-CFF-10",
        "client": "Hafizuddin Rahman (TD-CFF-10)",
        "nric": "831020-01-5010",
        "agent_code": "A0110",
        "agent_name": "Agent Siti Sarah",
        "policy_no": "POL-TD10",
        "income": 100000,
        "life_priority": "Income Protection",
        "needs": "Income Protection — replace lost salary in the event of death or TPD.",
        "shortfall": 200000,
        "sum_assured": 260000,          # FNA = 130%, NO reason -> Not OK
        "plan_code": "EDU1",
        "plan_name": "EduFund Children's Education Savings Plan (mismatch with Income Protection)",
        "annualised_premium": 45000,    # P/I = 45%, NO reason -> Not OK
        "premium": 45000.00,
        "frequency": "YEARLY",
        "pi_section": "Section M left blank. No reason provided for Premium / Income ratio of 45% exceeding 30%.",
        "fna_section": "Total recommended sum assured (RM260,000) is 130% of FNA shortfall (RM200,000). No FNA reason provided.",
        "pad_match": False,
        "pad_reason": "",
        "pad_statement": "",
        "pad_justification": "",
    },
]


def _write_td_pdf(spec: dict, path: Path):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    p = _Page(c, f"NBZ-FCFFF-V016-072026 FPMS  (TEST DATA: {spec['id']})")
    p.line("CUSTOMER FACT FIND FORM", 14, True, 22)
    p.line(f"Agent Code: {spec['agent_code']}    Agent Name: {spec['agent_name']}    Policy No: {spec['policy_no']}", 9)
    p.gap()

    p.line("A. MY PERSONAL DETAILS (PROPOSER / LIFE ASSURED)", 11, True)
    p.line(f"Name: {spec['client']}    NRIC / Passport No.: {spec['nric']}")
    p.line(f"Annual Earned Income (RM): {spec['income']:,.0f}")
    p.gap()

    p.line("H. YOUR FINANCIAL NEEDS ANALYSIS (FNA)", 11, True)
    if spec["shortfall"] is not None:
        p.line(f"{spec['life_priority']}: Amount of insurance protection needed (FNA shortfall) = RM {spec['shortfall']:,.0f}")
    else:
        p.line(f"{spec['life_priority']}: No shortfall figure (no FNA component — Not Applicable)")
    p.gap()

    p.line("YOUR LIFE PRIORITIES AND RECORD OF ADVICE / RECOMMENDATIONS", 11, True)
    p.line(f"Life Priority: {spec['life_priority']}    Priority Rank: 1    Reasons: b (To start a new plan)")
    p.line(f"Client's Stated Needs: {spec['needs']}")
    p.line(
        f"Name of Recommended Plan: {spec['plan_name']} ({spec['plan_code']})    "
        f"Recommended Sum Assured (RM): {spec['sum_assured']:,.0f}"
    )
    p.line(
        f"Premium (RM): {_rm(spec['premium'])}    Frequency: {spec['frequency']}    "
        f"Annualised Premium (RM): {_rm(spec['annualised_premium'])}"
    )
    p.gap()

    p.line("M. CHECKLIST, EXCEPTIONS & PRODUCT ADVISORY DECLARATION (PAD)", 11, True)
    p.line("1. Premium / Income (P/I) Ratio Check", 10, True)
    for ln in spec["pi_section"].splitlines():
        p.line(ln, 9, gap=13)
    p.gap(5)

    p.line("2. Financial Needs Analysis (FNA) Check", 10, True)
    for ln in spec["fna_section"].splitlines():
        p.line(ln, 9, gap=13)
    p.gap(5)

    p.line("3. Product Advisory Declaration (PAD)", 10, True)
    if spec["pad_match"]:
        p.line("Recommended plan matches the client's primary Life Priority and needs. No PAD mismatch declaration required.", 9)
    else:
        p.line("Plan recommended DOES NOT MATCH the client's stated Life Priority / needs.", 9, True)
        p.line(f"PAD Reason for Mismatch: {spec.get('pad_reason') or '(blank — not filled)'}", 9)
        p.line(f"PAD Comprehensive Statement: {spec.get('pad_statement') or '(blank — not filled)'}", 9)
        p.line(f"PAD Justification: {spec.get('pad_justification') or '(blank — not filled)'}", 9)

    c.showPage()
    c.save()
    path.write_bytes(buf.getvalue())


def _write_quotation_pdf(path: Path, client: str, plan_name: str, plan_code: str,
                         benefit_str: str, annualised: float, monthly: float, mode: str = "Yearly"):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    p = _Page(c)
    p.line("Great Eastern Life Assurance (Malaysia) Berhad (SAMPLE, fictional data)", 12, True, 22)
    p.line("A Life Insurance Benefit Illustration For", 11)
    p.line(client.upper(), 14, True, 22)
    p.line(f"Plan Type: {plan_name}")
    c.showPage()

    p = _Page(c)
    p.line("Life Insurance Benefit Illustration", 12, True, 22)
    p.line(f"Product Name: {plan_name} ({plan_code})        Premium Mode: {mode}")
    p.line(f"Life Assured's Details    Name: {client.upper()}")
    p.gap()
    # Draw columns at explicit x-coordinates so a blank Benefit Amount cannot column-shift into Annualised Premium
    y_head = p.y
    c.setFont("Helvetica-Bold", 9)
    c.drawString(48, y_head, "Plan")
    c.drawString(260, y_head, "Benefit Amount (RM)")
    c.drawString(375, y_head, "Annualised Premium (RM)")
    c.drawString(495, y_head, "Monthly Premium (RM)")

    y_row = y_head - 18
    c.setFont("Helvetica", 9)
    c.drawString(48, y_row, f"Basic Plan: {plan_name} ({plan_code})")
    c.drawString(260, y_row, benefit_str.strip() if benefit_str.strip() else "— (blank)")
    c.drawString(375, y_row, _rm(annualised))
    c.drawString(495, y_row, _rm(monthly))

    y_tot = y_row - 18
    c.setFont("Helvetica-Bold", 9)
    c.drawString(48, y_tot, "Total (RM)")
    c.drawString(375, y_tot, _rm(annualised))
    c.drawString(495, y_tot, _rm(monthly))
    c.showPage()
    c.save()
    path.write_bytes(buf.getvalue())


def _write_form_images(out_dir: Path):
    """Render a clean, readable 1-page CFF form image in PNG, JPG, and TIFF for TC-UPL-03."""
    img = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(img)
    try:
        font_title = ImageFont.truetype("arialbd.ttf", 28)
        font_head = ImageFont.truetype("arialbd.ttf", 22)
        font_body = ImageFont.truetype("arial.ttf", 19)
    except Exception:
        font_title = font_head = font_body = ImageFont.load_default()

    lines = [
        ("NBZ-FCFFF-V016-072026 FPMS  (IMAGE FORMAT TEST COPY)", font_body),
        ("CUSTOMER FACT FIND FORM", font_title),
        ("", font_body),
        ("A. MY PERSONAL DETAILS", font_head),
        ("Life Assured: MASTER Testing Son (Student, No Income)", font_body),
        ("Proposer: Testing Mother", font_body),
        ("Proposer Annual Earned Income (RM): 55,000", font_body),
        ("", font_body),
        ("H. YOUR FINANCIAL NEEDS ANALYSIS", font_head),
        ("Savings & Investment: No FNA component (Not Applicable)", font_body),
        ("", font_body),
        ("RECORD OF ADVICE / RECOMMENDATIONS", font_head),
        ("Life Priority: Savings & Investment    Priority: 1    Reason: b (New plan)", font_body),
        ("Name of Plan: SmartInvest Premier 3 (SIP3)", font_body),
        ("Sum Assured (RM): 10,000    Premium (RM): 4,000.00 MONTHLY (Annualised RM 48,000.00)", font_body),
        ("", font_body),
        ("M. CHECKLIST & EXCEPTIONS", font_head),
        ("P/I Ratio exceeds 30% acknowledged. Income sources:", font_body),
        ("- Premium paid by family members: RM 50,000", font_body),
        ("- Allowances from family members: RM 24,000", font_body),
    ]
    y = 70
    for text, fnt in lines:
        if text:
            draw.text((70, y), text, fill="black", font=fnt)
        y += 42

    img.save(out_dir / "TD-MPOS.png", "PNG")
    img.save(out_dir / "TD-MPOS.jpg", "JPEG", quality=92)
    img.save(out_dir / "TD-MPOS.tiff", "TIFF", compression="tiff_lzw")

    # Also create a compressed TIFF quotation image for TC-UPL-05 (well under 4.4 MB limit)
    qimg = Image.new("RGB", (1240, 900), "white")
    qdraw = ImageDraw.Draw(qimg)
    qlines = [
        ("Great Eastern Life Assurance (Malaysia) Berhad", font_title),
        ("Life Insurance Benefit Illustration (TIFF Test)", font_head),
        ("Product Name: SmartInvest Premier 3 (SIP3)", font_body),
        ("Benefit Amount (RM): 10,000", font_body),
        ("Annualised Premium (RM): 48,000.00    Monthly Premium (RM): 4,000.00", font_body),
    ]
    y = 70
    for text, fnt in qlines:
        qdraw.text((70, y), text, fill="black", font=fnt)
        y += 50
    qimg.save(out_dir / "TD-QUOTATION.tiff", "TIFF", compression="tiff_lzw")


def _write_blank_pdf(path: Path):
    """Completely blank 1-page PDF for TC-EXT-04 (unreadable form)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.showPage()
    c.save()
    path.write_bytes(buf.getvalue())


def _write_unsupported_docx(path: Path):
    d = docx.Document()
    d.add_heading("Unsupported CFF Test Document", level=1)
    d.add_paragraph("This .docx file is used for TC-UPL-07 to verify unsupported file types are refused.")
    d.save(str(path))


def _write_sample_csv(path: Path):
    path.write_text(
        "Policy Number,Agent Number,Agent Name,Life Priority,Plan Name,CFF Option,Annual Earned Income,Annualised Premium,FNA Shortfall,Recommended Sum Assured,P/I Reason,FNA Reason,Client Needs,ROA Plan,PAD Verdict,PAD Reason,PAD Statement,PAD Justification\n"
        "P-CSV01,A201,Agent Tan,Savings & Investment,SmartInvest Premier 3,Option 2,\"100,000\",24000,,,,,\"Save for the future, flexible top-up\",SmartInvest Premier 3,match,,,\n",
        encoding="utf-8",
    )


def _write_master_listing_xlsx(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Listing"
    ws.append(["Policy Number", "Agent Number", "Product Code", "Product Name", "Life Priority", "CFF Option", "Policy Status", "Date"])
    ws.append(["P-ML001", "A001", "SIP3", "SmartInvest Premier 3", "Savings & Investment", "Option 2", "Inforce", "2026-12-01"])
    ws.append(["P-ML002", "A002", "MED1", "MediCare One", "Medical / HealthCare", "Option 1", "Inforce", "2026-12-01"])
    wb.save(str(path))


def prepare_all(force: bool = False):
    out = config.CRAFTED_DIR
    out.mkdir(parents=True, exist_ok=True)
    created = []

    for spec in TD_FORMS:
        p = out / f"{spec['id']}.pdf"
        if force or not p.exists():
            _write_td_pdf(spec, p)
            created.append(p.name)

    # Matching quotation for TD-CFF-01 (TC-E2E-01)
    q1 = out / "TD-CFF-01.quotation.pdf"
    if force or not q1.exists():
        _write_quotation_pdf(
            q1,
            client="Tan Wei Ming (TD-CFF-01)",
            plan_name="Great MediCare One Medical Card",
            plan_code="MED1",
            benefit_str="200,000",
            annualised=20000.00,
            monthly=1666.67,
            mode="Yearly",
        )
        created.append(q1.name)

    # CFF-2004 quotation with Benefit Amount blanked (TC-CR2-05)
    q4 = out / "CFF-2004-blank-benefit.quotation.pdf"
    if force or not q4.exists():
        _write_quotation_pdf(
            q4,
            client="Sample Client Four",
            plan_name="MediCare One",
            plan_code="MED1",
            benefit_str="       ",
            annualised=3000.00,
            monthly=250.00,
            mode="Monthly",
        )
        created.append(q4.name)

    if force or not (out / "TD-MPOS.png").exists() or not (out / "TD-QUOTATION.tiff").exists():
        _write_form_images(out)
        created.extend(["TD-MPOS.png", "TD-MPOS.jpg", "TD-MPOS.tiff", "TD-QUOTATION.tiff"])

    for fname, fn in (
        ("TD-BLANK.pdf", _write_blank_pdf),
        ("TD-UNSUPPORTED.docx", _write_unsupported_docx),
        ("TD-SAMPLE.csv", _write_sample_csv),
        ("TD-MASTER-LISTING.xlsx", _write_master_listing_xlsx),
    ):
        p = out / fname
        if force or not p.exists():
            fn(p)
            created.append(p.name)

    return created


if __name__ == "__main__":
    made = prepare_all(force=True)
    print(f"Prepared {len(made)} crafted test data files in {config.CRAFTED_DIR}:")
    for m in made:
        print("  -", m)
