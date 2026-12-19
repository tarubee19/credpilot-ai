"""Check the configured Gemini key and model without generating anything (metadata calls only).

    python evaluation/gemini_preflight.py
"""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from credpilot.config import get_settings  # noqa: E402


def main() -> None:
    s = get_settings()
    key = s.gemini_api_key.get_secret_value().strip()
    out = {"checked_at": datetime.now(UTC).isoformat(timespec="seconds"), "key_present": bool(key),
           "model": s.gemini_model, "generation_requests": 0,
           "billing_status": "cannot be read with an API key; check the project in Google AI Studio"}
    if key:
        from google import genai

        client = genai.Client(api_key=key)
        try:
            model = client.models.get(model=s.gemini_model)
            out |= {"available": True, "input_token_limit": model.input_token_limit,
                    "output_token_limit": model.output_token_limit,
                    "actions": sorted(model.supported_actions or [])}
        except Exception as exc:  # noqa: BLE001 - report the class only; messages can echo requests
            out |= {"available": False, "error": type(exc).__name__}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
