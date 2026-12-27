"""Retrieval ablation: BM25 only, vector only, hybrid (RRF), hybrid + reranker, on the same questions.

Two sources, scored the same way for every configuration:

* FinQA official dev split (external, MIT): rank each question's own page sentences and table rows against
  the annotated supporting facts. This is a development split of an external dataset, not a held-out test.
* The independent benchmark's document questions (dev / validation / test), through the real retriever
  and pgvector. Per-case results are never written, only totals.

    python evaluation/rag_ablation.py finqa
    python evaluation/rag_ablation.py independent
"""
import argparse
import json
import math
import random
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation" / "independent"))

MODES = ("bm25", "vector", "hybrid", "hybrid_rerank")
KS = (1, 3, 5)


def summarise(per_question: list[dict]) -> dict:
    """per_question: {"recall": {k: x}, "hit": {k: 0/1}, "precision5": x, "rr": x, "ndcg5": x}."""
    n = len(per_question)
    out = {"n": n}
    for k in KS:
        out[f"recall_at_{k}"] = round(sum(q["recall"][k] for q in per_question) / n, 4)
        out[f"hit_at_{k}"] = round(sum(q["hit"][k] for q in per_question) / n, 4)
    out["precision_at_5"] = round(sum(q["precision5"] for q in per_question) / n, 4)
    out["mrr"] = round(sum(q["rr"] for q in per_question) / n, 4)
    out["ndcg_at_5"] = round(sum(q["ndcg5"] for q in per_question) / n, 4)
    return out


def score(order: list, gold: set) -> dict:
    """Binary relevance. `order` is the ranked ids; recall is the share of gold items found."""
    top5 = order[:5]
    dcg = sum(1 / math.log2(r + 1) for r, i in enumerate(top5, 1) if i in gold)
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(len(gold), 5) + 1))
    return {"recall": {k: len(gold & set(order[:k])) / len(gold) for k in KS},
            "hit": {k: int(bool(gold & set(order[:k]))) for k in KS},
            "precision5": len(gold & set(top5)) / 5,
            "rr": next((1 / r for r, i in enumerate(order, 1) if i in gold), 0.0),
            "ndcg5": dcg / ideal if ideal else 0.0}


def bootstrap_gain(a: list[float], b: list[float], rounds: int = 2000, seed: int = 4387) -> dict:
    """Paired bootstrap of the mean difference b - a, and of the relative gain (b - a) / a."""
    rng = random.Random(seed)
    n = len(a)
    diffs, rel = [], []
    for _ in range(rounds):
        idx = [rng.randrange(n) for _ in range(n)]
        ma, mb = sum(a[i] for i in idx) / n, sum(b[i] for i in idx) / n
        diffs.append(mb - ma)
        if ma > 0:
            rel.append((mb - ma) / ma)
    diffs.sort()
    rel.sort()
    lo, hi = int(0.025 * len(diffs)), int(0.975 * len(diffs)) - 1
    return {"absolute_gain": round(sum(b) / n - sum(a) / n, 4),
            "absolute_ci95": [round(diffs[lo], 4), round(diffs[hi], 4)],
            "relative_gain": round((sum(b) - sum(a)) / sum(a), 4) if sum(a) else None,
            "relative_ci95": [round(rel[lo], 4), round(rel[hi], 4)] if rel else None}


def finqa(limit: int) -> dict:
    from credpilot.config import get_settings
    from credpilot.rag.embeddings import embed_documents, embed_query, rerank
    from credpilot.rag.retriever import POOL, fuse, keyword_ranking
    from finqa_retrieval import DATA, passages

    examples = json.loads(DATA.read_text(encoding="utf-8"))
    if limit:
        examples = random.Random(4387).sample(examples, min(limit, len(examples)))
    results = {m: [] for m in MODES}
    for ex in examples:
        items = passages(ex)
        gold = set(ex["qa"].get("gold_inds", {})) & set(items)
        if not gold:
            continue
        ids = list(items)
        texts = [items[i] for i in ids]
        question = ex["qa"]["question"]
        q = embed_query(question)
        sims = [sum(a * b for a, b in zip(q, v)) for v in embed_documents(texts)]
        ranked_vector = [i for _, i in sorted(zip(sims, ids), key=lambda p: -p[0])]
        ranked_bm25 = keyword_ranking(question, ids, texts)
        # Items with no term in common are unranked by BM25; they follow in a fixed order.
        ranked_bm25 += [i for i in ids if i not in set(ranked_bm25)]
        fused = fuse(ranked_vector[:POOL], keyword_ranking(question, ids, texts))
        pool = sorted(fused, key=lambda i: -fused[i])[:POOL]
        reranked = [i for _, i in sorted(zip(rerank(question, [items[i] for i in pool]), pool),
                                         key=lambda p: -p[0])]
        results["bm25"].append(score(ranked_bm25, gold))
        results["vector"].append(score(ranked_vector, gold))
        results["hybrid"].append(score(pool, gold))
        results["hybrid_rerank"].append(score(reranked, gold))
    s = get_settings()
    base = [q["recall"][5] for q in results["bm25"]]
    return {"source": "FinQA official dev split (external; a development split, not a held-out test)",
            "embedding": s.embedding_provider, "reranker": s.reranker,
            "configs": {m: summarise(results[m]) for m in MODES},
            "recall_at_5_gain_over_bm25": {m: bootstrap_gain(base, [q["recall"][5] for q in results[m]])
                                           for m in MODES if m != "bm25"},
            "recall_at_5_gain_of_rerank_over_hybrid": bootstrap_gain(
                [q["recall"][5] for q in results["hybrid"]], [q["recall"][5] for q in results["hybrid_rerank"]])}


def independent() -> dict:
    import load_world

    ctx = load_world.prepare("credpilot_rag_ablation")  # before the application reads its settings
    from credpilot import db as database
    from credpilot.agents.understand import find_companies
    from credpilot.config import get_settings
    from credpilot.rag import retriever

    today = date(2026, 12, 19)
    out = {}
    for split in ("dev", "validation", "test"):
        cases = [c for c in json.loads((ROOT / "evaluation" / "independent" / "data" / f"{split}.json")
                                       .read_text(encoding="utf-8")) if c["category"] == "rag"]
        results = {m: [] for m in MODES}
        wrong_version = {m: 0 for m in MODES}
        for case in cases:
            want = case["expected"]
            names = find_companies(case["question"], list(ctx["companies"]))
            for mode in MODES:
                with database.session() as db:
                    hits = retriever.search(db, ctx["org_id"], case["question"], k=5, as_of=today, mode=mode,
                                            company_id=ctx["companies"].get(names[0]) if names else None)
                holds = lambda text: want["quote"] in " ".join(text.split())  # noqa: E731
                order = [i for i, h in enumerate(hits)]
                gold_rank = {i for i, h in enumerate(hits) if h.doc_key == want["doc_key"]
                             and h.version == want["version"] and holds(h.text)}
                results[mode].append(score(order, gold_rank or {-1}) if gold_rank else score(order, {-1}))
                top = hits[0] if hits else None
                if top and top.doc_key == want["doc_key"] and top.version != want["version"]:
                    wrong_version[mode] += 1
        out[split] = {m: {**summarise(results[m]), "top1_right_document_wrong_version": wrong_version[m]}
                      for m in MODES}
        # Paired bootstrap computed in memory; per-case results are not written.
        for base_mode in ("vector", "bm25", "hybrid"):
            base = [q["recall"][5] for q in results[base_mode]]
            out[split][f"recall_at_5_gain_of_hybrid_rerank_over_{base_mode}"] = bootstrap_gain(
                base, [q["recall"][5] for q in results["hybrid_rerank"]])
    s = get_settings()
    return {"source": "independent benchmark v1.0 document questions, real retriever with pgvector",
            "embedding": s.embedding_provider, "reranker": s.reranker, "splits": out}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=("finqa", "independent"))
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    result = finqa(args.limit) if args.source == "finqa" else independent()
    from credpilot.config import get_settings

    s = get_settings()
    result["commit"] = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                                      text=True).stdout.strip()
    result["generated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    out = ROOT / "evaluation" / "results" / f"ablation_{args.source}_{s.embedding_provider}_{s.reranker}.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1)[:3500])
    print("->", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
