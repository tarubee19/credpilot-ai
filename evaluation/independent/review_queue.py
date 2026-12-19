"""Write the queue of cases a person should check: every dev and validation case the application and the
ground truth disagree on, plus a seeded spot check from each category.

    python evaluation/independent/review_queue.py       writes review_queue.csv

The application's answer is shown for disputed dev and validation cases only. Test cases appear without
it, so reviewing them reveals nothing to tune against.
"""
import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).parent
SEED = 2718
PER_CATEGORY = 5


def main() -> None:
    cases = {split: {c["id"]: c for c in json.loads((HERE / "data" / f"{split}.json").read_text("utf-8"))}
             for split in ("dev", "validation", "test")}
    queue: dict[str, dict] = {}

    def add(split: str, case: dict, reason: str, got: object = "") -> None:
        queue.setdefault(case["id"], {
            "id": case["id"], "split": split, "category": case["category"], "reason": reason,
            "question": case["question"], "expected": json.dumps(case["expected"], default=str),
            "application_answer": json.dumps(got, default=str) if got != "" else "",
            "reviewer": "", "verdict (correct / wrong / ambiguous)": "", "notes": ""})

    for split in ("dev", "validation"):
        report = json.loads((HERE / "results" / f"final_rules_{split}.json").read_text("utf-8"))
        for failure in report["failures"]:
            add(split, cases[split][failure["id"]], "disputed", failure["got"])
    for split, by_id in cases.items():
        for category in sorted({c["category"] for c in by_id.values()}):
            group = [c for c in by_id.values() if c["category"] == category]
            for case in random.Random(SEED).sample(group, min(PER_CATEGORY, len(group))):
                add(split, case, "spot check")
    path = HERE / "review_queue.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(next(iter(queue.values()))), lineterminator="\n")
        writer.writeheader()
        writer.writerows(queue.values())
    disputed = sum(r["reason"] == "disputed" for r in queue.values())
    print(f"{len(queue)} cases ({disputed} disputed, {len(queue) - disputed} spot checks) -> {path.name}")


if __name__ == "__main__":
    main()
