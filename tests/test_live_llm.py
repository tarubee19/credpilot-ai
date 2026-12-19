"""Opt-in calls to the real Gemini API (spends a few hundred tokens of quota).

    CREDPILOT_LIVE_TESTS=1 pytest tests/test_live_llm.py
"""
import os

import pytest
from credpilot.llm import provider as llm

pytestmark = pytest.mark.skipif(os.getenv("CREDPILOT_LIVE_TESTS") != "1",
                                reason="set CREDPILOT_LIVE_TESTS=1 to call the real API")


def test_real_structured_request():
    provider = llm.GeminiProvider()  # raises if the key is missing
    provider.check()
    schema = {"type": "object", "additionalProperties": False, "required": ["total", "note"],
              "properties": {"total": {"type": "integer"}, "note": {"type": ["string", "null"]}}}
    out, usage = provider.structured("Answer in the schema.", "What is 2 plus 3? Leave note null.", schema)
    assert out["total"] == 5
    assert usage.input_tokens > 0 and usage.output_tokens > 0
