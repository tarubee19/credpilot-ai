"""Measure text and table extraction on the synthetic collection.

    python evaluation/ocr/run.py          writes evaluation/ocr/results.json
"""
import json
import re
import sys
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[1] / "backend"))

from credpilot.documents.ingest import extract  # noqa: E402

from evaluation.ocr.collection import collection  # noqa: E402

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def measure(doc: dict) -> dict:
    started = time.perf_counter()
    got = extract(doc["name"] + ".pdf", doc["data"])
    seconds = time.perf_counter() - started
    truth = [normalise(" ".join(p)) for p in doc["text"]]
    read = [normalise(p) for p in got.pages]
    errors = sum(distance(t, r) for t, r in zip(truth, read)) + sum(len(t) for t in truth[len(read):])
    wanted = Counter(n for t in truth for n in _NUMBER.findall(t))
    found = Counter(n for r in read for n in _NUMBER.findall(r))
    expected = set(doc["figures"])
    actual = {(f["line_item"], f["fiscal_year"], f["value"]) for f in got.meta.get("figures", [])}
    ocr_pages = [p for p in got.meta["pages"] if p["method"] == "ocr"]
    return {
        "document": doc["name"], "pages": len(got.pages), "ocr_pages": len(ocr_pages),
        "char_accuracy": round(max(0.0, 1 - errors / sum(map(len, truth))), 4),
        "numbers_correct": sum((wanted & found).values()), "numbers_total": sum(wanted.values()),
        "figures_correct": len(expected & actual), "figures_expected": len(expected),
        "figures_wrong": sorted(map(list, actual - expected)),
        "min_ocr_confidence": min((p["confidence"] for p in ocr_pages), default=None),
        "warnings": got.warnings, "seconds": round(seconds, 2),
    }


def main() -> None:
    rows = [measure(d) for d in collection()]
    out = {"engine": f"rapidocr {version('rapidocr')}", "documents": rows,
           "note": "Synthetic, clean-font pages. Real scans (handwriting, skew, stamps, photos) will do worse."}
    (HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['document']:24} chars {r['char_accuracy']:.3f}  numbers {r['numbers_correct']}/{r['numbers_total']}"
              f"  figures {r['figures_correct']}/{r['figures_expected']}  wrong {len(r['figures_wrong'])}"
              f"  conf {r['min_ocr_confidence']}  {r['seconds']}s")


if __name__ == "__main__":
    main()
