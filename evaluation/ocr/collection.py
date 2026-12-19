"""Synthetic document collection with known contents: digital, scanned, degraded and rotated PDFs.

Everything is generated from the constants below, so the expected text and figures are independent of
any extractor. All companies and numbers are fictional.
"""
import io
import random

import pymupdf
from PIL import Image, ImageFilter

YEARS = (2025, 2024)
INCOME = [("Revenue", "revenue", "1,482.5", "1,310.0"), ("Cost of sales", "cost_of_goods_sold", "902.3", "818.7"),
          ("Gross profit", "gross_profit", "580.2", "491.3"),
          ("Operating income", "operating_income", "211.4", "176.9"),
          ("Interest expense", "interest_expense", "38.6", "41.2"), ("Net income", "net_income", "129.8", "101.5")]
BALANCE = [("Cash and cash equivalents", "cash_and_equivalents", "164.2", "139.0"),
           ("Accounts receivable", "accounts_receivable", "233.9", "207.4"),
           ("Current assets", "current_assets", "611.0", "540.8"), ("Total assets", "total_assets", "1,904.7", "1,766.1"),
           ("Current liabilities", "current_liabilities", "352.6", "331.9"),
           ("Total debt", "total_debt", "604.0", "648.5"), ("Total equity", "total_equity", "812.3", "717.8")]
PROSE = [
    "Management commentary",
    "Revenue grew because of higher volumes in the industrial coatings division.",
    "The company repaid 45 million of term borrowings during the year.",
    "Liquidity remained adequate and no covenant was breached at year end.",
    "Capital expenditure was concentrated on the second production line.",
]
POLICY_OLD = ["Harbour Finance Lending Policy version 1.0", "1. Liquidity",
              "The current ratio must be at least 1.10.", "2. Leverage", "The debt-to-equity ratio must not exceed 2.50."]
POLICY_NEW = ["Harbour Finance Lending Policy version 2.0", "1. Liquidity",
              "The current ratio must be at least 1.25.", "2. Leverage", "The debt-to-equity ratio must not exceed 2.00.",
              "This version supersedes version 1.0."]


def _text_page(doc, lines, *, size=12, top=72):
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((60, top + i * size * 1.9), line, fontsize=size)
    return page


def _table_page(doc, title, rows, *, unit_line="Amounts in USD millions"):
    page = doc.new_page()
    page.insert_text((60, 70), title, fontsize=14)
    page.insert_text((60, 92), unit_line, fontsize=10)
    y = 130
    for label, a, b in [("Line item", f"FY{YEARS[0]}", f"FY{YEARS[1]}")] + [(r[0], r[2], r[3]) for r in rows]:
        page.insert_text((60, y), label, fontsize=11)
        page.insert_text((330, y), a, fontsize=11)
        page.insert_text((440, y), b, fontsize=11)
        page.draw_line((55, y + 6), (520, y + 6), width=0.5)
        y += 24
    return page


def _page_text(title, rows):
    return [title, "Amounts in USD millions", f"Line item FY{YEARS[0]} FY{YEARS[1]}"] + [
        f"{r[0]} {r[2]} {r[3]}" for r in rows]


def _figures(rows):
    return [(r[1], year, r[2 + i].replace(",", "")) for r in rows for i, year in enumerate(YEARS)]


def _save(doc) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True, no_new_id=True)
    doc.close()
    return data


def scan(data: bytes, *, dpi=200, quality=85, rotate=0, noise=0.0, blur=0.0, pages=None, seed=11) -> bytes:
    """Rasterise a PDF into image-only pages, as a scanner would. `pages` limits which are rasterised."""
    rng = random.Random(seed)
    out = pymupdf.open()
    with pymupdf.open(stream=data, filetype="pdf") as src:
        for number, page in enumerate(src):
            if pages is not None and number not in pages:
                out.insert_pdf(src, from_page=number, to_page=number)
                continue
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
            if blur:
                image = image.filter(ImageFilter.GaussianBlur(blur))
            if noise:
                pixels = image.load()
                for _ in range(int(image.width * image.height * noise)):
                    pixels[rng.randrange(image.width), rng.randrange(image.height)] = rng.randrange(256)
            if rotate:
                image = image.rotate(rotate, expand=True)
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=quality)
            sheet = out.new_page(width=image.width * 72 / dpi, height=image.height * 72 / dpi)
            sheet.insert_image(sheet.rect, stream=buffer.getvalue())
    return _save(out)


def collection() -> list[dict]:
    """name, data, the text on each page, and the table figures that are really there."""
    def prose():
        d = pymupdf.open()
        _text_page(d, PROSE)
        return _save(d)

    def statements():
        d = pymupdf.open()
        _table_page(d, "Meridian Coatings income statement", INCOME)
        _table_page(d, "Meridian Coatings balance sheet", BALANCE)
        return _save(d)

    def report():
        d = pymupdf.open()
        _text_page(d, PROSE)
        _table_page(d, "Selected income figures", INCOME)
        _table_page(d, "Selected balance figures", BALANCE)
        return _save(d)

    def policy(lines):
        d = pymupdf.open()
        _text_page(d, lines)
        return _save(d)

    statement_text = [_page_text("Meridian Coatings income statement", INCOME),
                      _page_text("Meridian Coatings balance sheet", BALANCE)]
    statement_figures = _figures(INCOME) + _figures(BALANCE)

    def item(name, data, text, figures=(), scanned=False):
        return {"name": name, "data": data, "text": text, "figures": list(figures), "scanned": scanned}

    return [
        item("digital_prose", prose(), [PROSE]),
        item("scanned_prose", scan(prose()), [PROSE], scanned=True),
        item("low_resolution", scan(prose(), dpi=90, quality=45), [PROSE], scanned=True),
        item("noisy_blurred", scan(prose(), dpi=110, quality=40, noise=0.02, blur=0.8), [PROSE], scanned=True),
        item("rotated_90", scan(prose(), rotate=90), [PROSE], scanned=True),
        item("rotated_180", scan(prose(), rotate=180), [PROSE], scanned=True),
        item("statements_digital", statements(), statement_text, statement_figures),
        item("statements_scanned", scan(statements()), statement_text, statement_figures, scanned=True),
        item("report_mixed", scan(report(), pages={1}),
             [PROSE, _page_text("Selected income figures", INCOME), _page_text("Selected balance figures", BALANCE)],
             _figures(INCOME) + _figures(BALANCE), scanned=True),
        item("policy_superseded", policy(POLICY_OLD), [POLICY_OLD]),
        item("policy_current_scanned", scan(policy(POLICY_NEW)), [POLICY_NEW], scanned=True),
    ]
