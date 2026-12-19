"""Start the API for the end-to-end scenarios.

With CREDPILOT_E2E_LLM_URL set, the real Gemini SDK is pointed at that local address, so timeout and
rate-limit handling can be exercised without sending anything to Google.
"""
import os
import sys

import uvicorn

if url := os.getenv("CREDPILOT_E2E_LLM_URL"):
    from google import genai

    original = genai.Client.__init__

    def patched(self, *args, **kwargs):
        kwargs["http_options"].base_url = url
        original(self, *args, **kwargs)

    genai.Client.__init__ = patched

uvicorn.run("credpilot.api.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
