"""Public-benchmark adapters, checked without a model or the downloaded data."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation" / "public"))

import convfinqa
import spider


def test_expressions_are_computed_by_python():
    assert convfinqa.compute("(60.94 - 25.14) / 25.14") == pytest.approx(1.42403, rel=1e-4)
    assert convfinqa.compute("3 > 2") == "yes"
    assert convfinqa.correct(0.14136, 0.14136) and not convfinqa.correct(14.136, 0.14136)


@pytest.mark.parametrize("expression", ["__import__('os')", "a + 1", "9 ** 999", "1/0", "[1]", "1 < 2"])
def test_anything_but_arithmetic_is_rejected(expression):
    with pytest.raises(ValueError):
        convfinqa.compute(expression)


def test_later_turns_get_computed_answers_not_gold():
    prompts = []

    def ask(system, prompt, schema):
        prompts.append(prompt)
        return {"expression": "10 + 1"}

    example = {"pre_text": ["a"], "post_text": [], "table": [["x", "1"]],
               "annotation": {"dialogue_break": ["first?", "second?"], "exe_ans_list": [999.0, 11.0]}}
    assert convfinqa.run_dialogue(example, ask) == [False, True]
    assert "A: 11.0" in prompts[1] and "999" not in prompts[1]


def test_spider_executor_is_read_only(tmp_path):
    path = tmp_path / "t.sqlite"
    db = sqlite3.connect(path)
    db.executescript("create table t(x); insert into t values (2), (1);")
    db.close()
    assert spider.execute(path, "select x from t order by x") == [(1,), (2,)]
    for sql in ("delete from t", "drop table t", "attach database 'x.db' as x", "pragma journal_mode=wal"):
        with pytest.raises(sqlite3.DatabaseError):
            spider.execute(path, sql)
        with pytest.raises(ValueError):
            spider.check_query(sql)
    assert spider.same_result([(1,), (2,)], [(2,), (1,)], ordered=False)
    assert not spider.same_result([(1,), (2,)], [(2,), (1,)], ordered=True)
