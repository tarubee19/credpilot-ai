"""File validation, table figures, OCR of scanned pages and figure conflicts."""
import pytest
from credpilot.documents import ocr
from credpilot.documents.ingest import IngestError, extract
from credpilot.documents.layout import statement_figures

from evaluation.ocr.collection import INCOME, YEARS, _table_page, collection, scan

needs_ocr = pytest.mark.skipif(not ocr.available(), reason="OCR extra is not installed")


@pytest.fixture(scope="module")
def docs():
    return {d["name"]: d for d in collection()}


def _figures(result):
    return {(f["line_item"], f["fiscal_year"], f["value"]) for f in result.meta["figures"]}


@pytest.mark.parametrize("name,data", [
    ("a.pdf", b"not a pdf at all"), ("a.pdf", b"%PDF-1.7 truncated garbage"), ("a.pdf", b""),
    ("a.xlsx", b"PK-broken"), ("a.txt", b"binary\x00\x00data"),
])
def test_corrupted_or_mislabelled_files_are_rejected(name, data):
    with pytest.raises(IngestError):
        extract(name, data)


def test_rows_that_do_not_line_up_are_skipped_not_guessed():
    rows = ["Amounts in USD millions", "Line item FY2025 FY2024", "Revenue 10 9", "Net income 3",
            "Unknown thing 4 5", "Total debt (1,200) 900"]
    figures, unit = statement_figures(rows)
    assert unit == "millions"
    assert [(f["line_item"], f["value"]) for f in figures] == [
        ("revenue", "10"), ("revenue", "9"), ("total_debt", "-1200"), ("total_debt", "900")]


def test_digital_table_figures(docs):
    result = extract("s.pdf", docs["statements_digital"]["data"])
    assert _figures(result) == set(docs["statements_digital"]["figures"])
    assert [p["method"] for p in result.meta["pages"]] == ["text", "text"]


def test_simultaneous_saves_of_one_file_do_not_collide(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from credpilot.config import get_settings
    from credpilot.documents.ingest import store_original

    monkeypatch.setattr(get_settings(), "var_dir", tmp_path)
    body = b"x" * 200_000
    with ThreadPoolExecutor(8) as pool:
        names = set(pool.map(lambda _: store_original(1, "a" * 64, "f.txt", body), range(40)))
    assert len(names) == 1 and (tmp_path / names.pop()).read_bytes() == body
    assert not list(tmp_path.rglob("*.part"))


@needs_ocr
def test_mixed_digital_and_scanned_pages(docs):
    result = extract("r.pdf", docs["report_mixed"]["data"])
    assert [p["method"] for p in result.meta["pages"]] == ["text", "ocr", "text"]
    assert _figures(result) == set(docs["report_mixed"]["figures"])
    assert any("OCR" in w for w in result.warnings)


@needs_ocr
def test_upside_down_page_is_read_in_order(docs):
    result = extract("u.pdf", docs["rotated_180"]["data"])
    assert result.meta["pages"][0]["rotation"] == 180
    text = result.pages[0]
    assert text.index("Management commentary") < text.index("Capital expenditure")


@needs_ocr
def test_blank_scan_is_reported_not_invented():
    import pymupdf

    blank = pymupdf.open()
    blank.new_page().draw_rect((100, 100, 200, 200))
    with pytest.raises(IngestError, match="no text"):
        extract("b.pdf", scan(blank.tobytes()))


def test_scanned_page_without_ocr_is_flagged(docs, monkeypatch):
    monkeypatch.setattr(ocr, "available", lambda: False)
    with pytest.raises(IngestError, match="no text"):
        extract("s.pdf", docs["scanned_prose"]["data"])


@needs_ocr
def test_scanned_statement_with_wrong_figure_is_reported_as_a_conflict(client, tokens, seeded):
    """Upload a scan whose revenue disagrees with the database, approve it, ask about conflicts."""
    import pymupdf

    abc = seeded["companies"]["ABC Ltd"]
    d = pymupdf.open()
    _table_page(d, "ABC Ltd income statement", [(INCOME[0][0], INCOME[0][1], "9,999.0", "8,888.0")])
    data = scan(d.tobytes())
    form = {"title": "ABC scanned statement", "doc_type": "financial_statement", "company_id": abc,
            "effective_from": "2026-01-01"}
    made = client.post("/api/documents", headers=tokens["admin"], data=form,
                       files={"file": ("abc.pdf", data, "application/pdf")}).json()
    assert made["pages"][0]["method"] == "ocr" and any("OCR" in w for w in made["warnings"])
    url = f"/api/document-versions/{made['id']}"
    figures = client.get(f"{url}/chunks", headers=tokens["admin"]).json()["figures"]
    assert {(f["fiscal_year"], f["value"]) for f in figures} == {(YEARS[0], "9999.0"), (YEARS[1], "8888.0")}
    ask = {"question": "Does ABC Ltd comply with our lending policy?"}

    def mismatches():
        out = client.post("/api/query", headers=tokens["analyst"], json=ask).json()
        return [c for c in out["conflicts"] if c["type"] == "figure_mismatch"
                and c["detail"]["document_value"].startswith(("9999", "8888"))]

    assert not mismatches()  # drafts are ignored
    client.patch(url, headers=tokens["admin"], json={"status": "approved"})
    found = mismatches()
    assert found and "scanned table" in found[0]["message"]
    client.patch(url, headers=tokens["admin"], json={"status": "rejected"})
