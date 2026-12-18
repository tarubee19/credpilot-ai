"""Retrieval on FinQA (MIT licence, https://github.com/czyssrs/FinQA), an external
benchmark this project did not write. For each question, rank the sentences and
table rows of its own report page and compare with the annotated supporting facts.

This measures retrieval only: it does not answer FinQA questions.

    python evaluation/finqa_retrieval.py --limit 300
"""
import argparse
import json
import random
import urllib.request
from pathlib import Path

from credpilot.config import get_settings
from credpilot.rag.embeddings import embed_documents, embed_query, rerank
from credpilot.rag.retriever import POOL, fuse, keyword_ranking

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "finqa" / "dev.json"
URL = "https://raw.githubusercontent.com/czyssrs/FinQA/main/dataset/dev.json"


def passages(example: dict) -> dict[str, str]:
    out = {f"text_{i}": s for i, s in enumerate(example["pre_text"] + example["post_text"])}
    header = example["table"][0]
    for i, row in enumerate(example["table"]):
        cells = " ; ".join(f"the {row[0]} of {h} is {v}" for h, v in zip(header[1:], row[1:]))
        out[f"table_{i}"] = cells or " ".join(row)
    return {k: v for k, v in out.items() if v.strip(" .")}


def rank(question: str, items: dict[str, str]) -> list[str]:
    ids = list(items)
    texts = [items[i] for i in ids]
    q = embed_query(question)
    scores = [sum(a * b for a, b in zip(q, v)) for v in embed_documents(texts)]
    vector = [i for _, i in sorted(zip(scores, ids), key=lambda p: -p[0])][:POOL]
    fused = fuse(vector, keyword_ranking(question, ids, texts))
    pool = sorted(fused, key=lambda i: -fused[i])[:POOL]
    final = rerank(question, [items[i] for i in pool])
    return [i for _, i in sorted(zip(final, pool), key=lambda p: -p[0])]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="seeded random sample; 0 = all")
    args = parser.parse_args()
    if not DATA.exists():
        DATA.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, DATA)
    examples = json.loads(DATA.read_text(encoding="utf-8"))
    if args.limit:
        examples = random.Random(4387).sample(examples, min(args.limit, len(examples)))
    recall3 = recall5 = mrr = used = 0.0
    for ex in examples:
        items = passages(ex)
        gold = set(ex["qa"].get("gold_inds", {})) & set(items)
        if not gold:
            continue
        order = rank(ex["qa"]["question"], items)
        used += 1
        recall3 += len(gold & set(order[:3])) / len(gold)
        recall5 += len(gold & set(order[:5])) / len(gold)
        mrr += next((1 / n for n, i in enumerate(order, 1) if i in gold), 0)
    s = get_settings()
    result = {"split": "dev", "n": int(used), "embedding": s.embedding_provider, "reranker": s.reranker,
              "recall_at_3": round(recall3 / used, 4), "recall_at_5": round(recall5 / used, 4),
              "mrr": round(mrr / used, 4)}
    out = ROOT / "evaluation" / "results" / f"finqa_{s.embedding_provider}_{s.reranker}{f'_sample{args.limit}' if args.limit else ''}.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
