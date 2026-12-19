"""The committed independent benchmark matches what the builder produces."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "evaluation" / "independent"
sys.path.insert(0, str(HERE))


def test_committed_cases_match_the_builder():
    import build

    fresh = {c["id"]: c for c in build.build()}
    committed = [c for s in build.SPLITS for c in json.loads((HERE / "data" / f"{s}.json").read_text("utf-8"))]
    assert len(committed) == len(fresh) == len({c["question"] for c in committed})
    for case in committed:
        case["expected"].pop("passage", None)  # added by verification against the database
        assert case == json.loads(json.dumps(fresh[case["id"]], default=str)), case["id"]
