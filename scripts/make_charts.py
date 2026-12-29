"""Draw the result charts in docs/figures/ as plain SVG (no plotting library needed).

    python scripts/make_charts.py

Every number below is copied from a measured result file; the source is named next to it. Nothing here is
estimated. Error bars are 95% Wilson intervals computed from the counts shown.
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
BLUE, ORANGE, GREY, INK, MUTED = "#2563eb", "#d97706", "#94a3b8", "#0f172a", "#64748b"
TEAL = "#0f766e"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;")


def bars(title: str, subtitle: str, rows: list[dict], path: str, note: str = "", label_w: int = 270) -> None:
    """Horizontal bars. Each row: label, value (0-1), text, colour, optional ci (lo, hi)."""
    w, top, row_h = 900, 78, 44
    plot_w = w - label_w - 150
    h = top + row_h * len(rows) + (54 if note else 30)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
         f'font-family="Segoe UI, Helvetica, Arial, sans-serif">',
         f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
         f'<text x="24" y="34" font-size="20" font-weight="600" fill="{INK}">{esc(title)}</text>',
         f'<text x="24" y="56" font-size="13" fill="{MUTED}">{esc(subtitle)}</text>']
    x0 = label_w
    for tick in (0, .25, .5, .75, 1):
        x = x0 + plot_w * tick
        s.append(f'<line x1="{x}" y1="{top - 8}" x2="{x}" y2="{top + row_h * len(rows)}" stroke="#e2e8f0"/>')
        s.append(f'<text x="{x}" y="{top - 14}" font-size="11" fill="{MUTED}" text-anchor="middle">{int(tick * 100)}%</text>')
    for i, r in enumerate(rows):
        y = top + i * row_h
        s.append(f'<text x="{x0 - 12}" y="{y + 24}" font-size="13" fill="{INK}" text-anchor="end">{esc(r["label"])}</text>')
        bw = plot_w * r["value"]
        s.append(f'<rect x="{x0}" y="{y + 8}" width="{max(bw, 1):.1f}" height="24" rx="3" fill="{r.get("color", BLUE)}"/>')
        end = x0 + bw
        if r.get("ci"):
            lo, hi = x0 + plot_w * r["ci"][0], x0 + plot_w * r["ci"][1]
            s.append(f'<line x1="{lo:.1f}" y1="{y + 20}" x2="{hi:.1f}" y2="{y + 20}" stroke="{INK}" stroke-width="1.5"/>')
            for xx in (lo, hi):
                s.append(f'<line x1="{xx:.1f}" y1="{y + 14}" x2="{xx:.1f}" y2="{y + 26}" stroke="{INK}" stroke-width="1.5"/>')
            end = hi
        s.append(f'<text x="{end + 8:.1f}" y="{y + 25}" font-size="13" font-weight="600" fill="{INK}">{esc(r["text"])}</text>')
    if note:
        s.append(f'<text x="24" y="{h - 18}" font-size="11.5" fill="{MUTED}">{esc(note)}</text>')
    s.append("</svg>")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / path).write_text("\n".join(s) + "\n", encoding="utf-8", newline="\n")


def grouped(title: str, subtitle: str, cats: list[tuple[str, int, int, int]], path: str, note: str) -> None:
    """Two bars per category: live Gemini vs rule mode, as a share of the category's cases."""
    w, top, row_h, label_w = 900, 100, 52, 150
    plot_w = w - label_w - 120
    h = top + row_h * len(cats) + 56
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
         f'font-family="Segoe UI, Helvetica, Arial, sans-serif">',
         f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
         f'<text x="24" y="34" font-size="20" font-weight="600" fill="{INK}">{esc(title)}</text>',
         f'<text x="24" y="56" font-size="13" fill="{MUTED}">{esc(subtitle)}</text>',
         f'<rect x="{label_w}" y="68" width="12" height="12" fill="{BLUE}"/>'
         f'<text x="{label_w + 18}" y="79" font-size="12" fill="{INK}">Live Gemini</text>'
         f'<rect x="{label_w + 120}" y="68" width="12" height="12" fill="{GREY}"/>'
         f'<text x="{label_w + 138}" y="79" font-size="12" fill="{INK}">Rule mode (no model)</text>']
    for tick in (0, .25, .5, .75, 1):
        x = label_w + plot_w * tick
        s.append(f'<line x1="{x}" y1="{top - 8}" x2="{x}" y2="{top + row_h * len(cats)}" stroke="#e2e8f0"/>')
        s.append(f'<text x="{x}" y="{top - 14}" font-size="11" fill="{MUTED}" text-anchor="middle">{int(tick * 100)}%</text>')
    for i, (name, n, gem, rules) in enumerate(cats):
        y = top + i * row_h
        s.append(f'<text x="{label_w - 12}" y="{y + 26}" font-size="13" fill="{INK}" text-anchor="end">{esc(name)} (n={n})</text>')
        for j, (val, col) in enumerate(((gem, BLUE), (rules, GREY))):
            bw = plot_w * val / n
            yy = y + 6 + j * 19
            s.append(f'<rect x="{label_w}" y="{yy}" width="{max(bw, 1):.1f}" height="16" rx="2" fill="{col}"/>')
            s.append(f'<text x="{label_w + bw + 6:.1f}" y="{yy + 12}" font-size="12" fill="{INK}">{val}/{n}</text>')
    s.append(f'<text x="24" y="{h - 18}" font-size="11.5" fill="{MUTED}">{esc(note)}</text>')
    s.append("</svg>")
    (OUT / path).write_text("\n".join(s) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    def row(label, k, n, color=BLUE):
        return {"label": label, "value": k / n, "text": f"{k / n:.1%}  ({k}/{n})", "color": color,
                "ci": wilson(k, n)}

    # reports/final_sql_benchmark.md; evaluation/independent/results/*.json
    bars("Text-to-SQL execution accuracy", "Held-out questions, answers checked by running the SQL",
         [row("Gemini, benchmark v1.0 test (n=51)", 31, 51),
          row("Gemini, Spider dev sample (n=50)", 39, 50, TEAL),
          row("Rule mode, v1.0 test, before repair", 17, 51, GREY),
          row("Rule mode, v1.0 test, after repair", 21, 51, GREY),
          row("Rule mode, paraphrase held-out (n=114)", 58, 114, GREY)],
         "sql_accuracy.svg",
         "Bars are accuracy; whiskers are 95% Wilson intervals. One live Gemini run; the benchmark is the author's own.")

    # evaluation/results/rag_ablation*.json, finqa_retrieval results (see reports/final_rag_benchmark.md)
    bars("Retrieval Recall@5 by method", "Independent benchmark, held-out split (39 questions)",
         [row("BM25", 28, 39, GREY), row("Vector (hash embeddings)", 24, 39, GREY),
          row("Hybrid (BM25 + vector, RRF)", 24, 39, GREY), row("Hybrid + lexical reranker", 29, 39, BLUE)],
         "retrieval_recall.svg",
         "Reranking beats un-reranked hybrid (+20.8% relative); BM25 alone is within noise of it. Counts = recall x 39.")

    bars("Retrieval Recall@5 on FinQA", "883 public questions over real filings (SEC-derived text)",
         [{"label": "BM25", "value": .834, "text": "83.4%", "color": GREY},
          {"label": "Vector", "value": .797, "text": "79.7%", "color": GREY},
          {"label": "Hybrid (RRF)", "value": .824, "text": "82.4%", "color": GREY},
          {"label": "Hybrid + reranker", "value": .820, "text": "82.0%", "color": BLUE}],
         "finqa_recall.svg",
         "On real filings reranking gives no gain: all four methods are within 4 points. Source: reports/final_rag_benchmark.md.")

    grouped("Held-out benchmark by category", "Cases passed per category, independent benchmark v1.0 test split",
            [("Text-to-SQL", 51, 31, 17), ("Retrieval + answers", 39, 3, 8), ("Numerical", 26, 23, 26),
             ("Hybrid policy", 24, 12, 8), ("Temporal", 22, 22, 22), ("Conflicts", 9, 9, 5),
             ("Abstention", 22, 22, 16)],
            "category_results.svg",
            "Rule-mode SQL shown before the paraphrase repair (21/51 after). Totals: Gemini 122/193, rules 102/193.")


if __name__ == "__main__":
    main()
