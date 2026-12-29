"""Build the Text-to-SQL fine-tuning set for the QLoRA experiment.

    python evaluation/finetune/build_train.py

Rules that keep the later measurement honest:

* Only the public *dev* wording is used (benchmark v1.0 dev templates and paraphrase v1.1 dev templates).
* Every training instance (company, metric, year, threshold ...) that appears in the v1.0 validation or test
  split, or in the private paraphrase test split, is excluded. Instances are compared through the SQL they
  need, which does not depend on wording. The private file is read only to compute these exclusions; nothing
  from it is printed or written.
* Each training query must execute and reproduce the independently computed expected rows (`truth.py`).
  The query text comes from the repository's rule-based generator, so no model wrote any label.
* No file produced here contains held-out wording or answers.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "evaluation" / "independent"))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

import build  # noqa: E402, I001  (a PyPI package named build exists)
import load_world  # noqa: E402
import paraphrase  # noqa: E402
import world  # noqa: E402

SEED = 4401
OUT = HERE / "data"


class Collect(build.Builder):
    """Like Builder, but keeps every instance with all dev phrasings and records its split."""

    def family(self, category, subtype, count, pool, templates, make):
        rng = random.Random(f"{SEED}-{subtype}")
        pool = list(pool)
        rng.shuffle(pool)
        picked = pool[:count]  # the instances the real benchmark uses
        for position, instance in enumerate(pool):
            fields, expected, _ = make(instance)
            self.cases.append({"subtype": subtype, "fields": fields, "rows": expected["rows"],
                               "reference": expected["reference_sql"], "dev": templates["dev"],
                               "in_benchmark": instance in picked, "position": position})


def v1_instances():
    b = Collect()
    build.sql_cases(b)
    return b.cases


def v1_held_out_sql() -> set[str]:
    """Reference SQL of every v1.0 validation and test case: those instances may never be trained on."""
    held = set()
    for split in ("validation", "test"):
        for case in json.loads((build.DATA / f"{split}.json").read_text(encoding="utf-8")):
            if case["category"] == "sql":
                held.add(case["expected"]["reference_sql"])
    return held


def para_dev_questions(rng, subtype, limit):
    """Dev-wording paraphrases of every instance of one family."""
    out = []
    for i, (fields, rows) in enumerate(paraphrase.instances(rng, subtype)[:limit]):
        words = dict(fields)
        if "m" in fields:
            words["m"] = (paraphrase.RATIO[fields["m"]] if fields["m"] in paraphrase.RATIO
                          else paraphrase._pick(rng, paraphrase.LABEL["dev"][fields["m"]]))
        if "d" in fields:
            words["d"] = paraphrase._pick(rng, paraphrase.DIR["dev"][fields["d"]])
        templates = paraphrase.TEMPLATES["dev"][subtype]
        out.append((fields, rows, templates[i % len(templates)].format(**words)))
    return out


def para_test_instances() -> list[tuple[str, dict]]:
    """(subtype, fields) of every instance in the private paraphrase test split, found by replaying its draw."""
    if not paraphrase._load_private_wording():
        return []
    seen: list[tuple[str, dict]] = []
    original = paraphrase.instances

    def spy(rng, subtype):
        got = original(rng, subtype)
        seen.extend((subtype, f) for f, _ in got[:paraphrase.COUNTS[subtype]])
        return got

    paraphrase.instances = spy
    try:
        paraphrase.make_cases("test")
    finally:
        paraphrase.instances = original
        for table in (paraphrase.LABEL, paraphrase.DIR, paraphrase.TEMPLATES, paraphrase.UNSUPPORTED):
            table.pop("test", None)
    return seen


def main() -> None:
    ctx = load_world.prepare("credpilot_ft")
    from credpilot.sql import rules_generator
    from credpilot.sql import service as sql_service
    from credpilot.sql.catalog import NOTES, schema_text
    from credpilot.sql.executor import execute

    org = ctx["org_id"]
    companies, industries = sql_service._vocabulary(org)

    def teacher(question, rows):
        """Rule-generated SQL, kept only if it runs and reproduces the independent answer."""
        sql = rules_generator.generate(question, companies, industries)
        if not sql:
            return None, "no_sql"
        try:
            got = execute(org, sql)
        except Exception as exc:  # noqa: BLE001 - an unusable teacher query is simply dropped
            return None, f"error:{type(exc).__name__}"
        return (sql, "ok") if build.rows_match(got["rows"], rows) else (None, "wrong_rows")

    # 1. SQL of every instance that must stay out of training.
    held_sql: set[str] = set()
    held_refs = v1_held_out_sql()
    for case in v1_instances():
        if case["reference"] in held_refs:
            question = case["dev"][0].format(**case["fields"])
            sql, _ = teacher(question, case["rows"])
            if sql:
                held_sql.add(sql)
    para_held = para_test_instances()
    rng_dev = random.Random("held-render")
    for subtype, fields in para_held:
        words = dict(fields)
        if "m" in fields:
            words["m"] = (paraphrase.RATIO[fields["m"]] if fields["m"] in paraphrase.RATIO
                          else paraphrase.LABEL["dev"][fields["m"]][0])
        if "d" in fields:
            words["d"] = paraphrase.DIR["dev"][fields["d"]][0]
        question = paraphrase.TEMPLATES["dev"][subtype][0].format(**words)
        # rows are not needed to render the query; accept whatever the generator returns for exclusion
        sql = rules_generator.generate(question, companies, industries)
        if sql:
            held_sql.add(sql)
    del rng_dev

    # 2. Training instances, dev wording only.
    rows_out, dropped = [], {"held_out": 0, "no_sql": 0, "wrong_rows": 0, "error": 0}
    seen_pairs: set[tuple[str, str]] = set()

    def add(subtype, question, rows, source):
        sql, why = teacher(question, rows)
        if sql is None:
            dropped["error" if why.startswith("error") else why] += 1
            return
        if sql in held_sql:
            dropped["held_out"] += 1
            return
        if (question, sql) in seen_pairs:
            return
        seen_pairs.add((question, sql))
        rows_out.append({"subtype": subtype, "source": source, "question": question, "sql": sql})

    for case in v1_instances():
        for template in case["dev"]:
            add(case["subtype"], template.format(**case["fields"]), case["rows"], "v1_dev_wording")
    rng = random.Random(SEED)
    for subtype in paraphrase.COUNTS:
        if subtype == "unsupported":
            continue
        for _fields, rows, question in para_dev_questions(rng, subtype, 10**6):
            add(subtype, question, rows, "para_dev_wording")

    # 3. Balance: lookups dominate the pool, so cap each family.
    rng = random.Random(SEED)
    cap = {"lookup": 500}
    by: dict[str, list] = {}
    for r in rows_out:
        by.setdefault(r["subtype"], []).append(r)
    final = []
    for subtype, group in sorted(by.items()):
        rng.shuffle(group)
        final += group[:cap.get(subtype, 250)]
    rng.shuffle(final)
    system = ("You write one PostgreSQL SELECT statement over the schema below. If the schema "
              "cannot answer the question, set answerable to false. Never invent columns.\n"
              f"{schema_text()}\n{NOTES}")
    OUT.mkdir(exist_ok=True)
    with (OUT / "train.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in final:
            f.write(json.dumps({"system": system, "question": r["question"],
                                "answer": json.dumps({"sql": r["sql"], "answerable": True}),
                                "subtype": r["subtype"], "source": r["source"]}) + "\n")
    counts = {k: len(v) for k, v in sorted(by.items())}
    used = {}
    for r in final:
        used[r["subtype"]] = used.get(r["subtype"], 0) + 1
    manifest = {"seed": SEED, "world_seed": world.SEED, "examples": len(final), "available_by_family": counts,
                "used_by_family": used, "dropped": dropped,
                "excluded_instances": {"sql_strings": len(held_sql)},
                "wording": "public dev wording only (v1.0 dev templates, paraphrase v1.1 dev templates)",
                "labels": "rule-based generator, verified by execution against independent ground truth"}
    (OUT / "train_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()
