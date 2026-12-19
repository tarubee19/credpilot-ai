"""Fail if anything that looks like a credential is tracked by Git or built into the frontend.

Prints the file and the kind of match, never the matched text.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "Google API key": re.compile(rb"AIza[0-9A-Za-z_\-]{35}"),
    "Anthropic or OpenAI key": re.compile(rb"sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{32,}"),
    "private key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "GitHub token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{36}"),
}


def configured_values() -> list[bytes]:
    """The actual secrets on this machine, so that a key of any shape is caught."""
    names = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CREDPILOT_JWT_SECRET")
    values = [os.getenv(n, "") for n in names]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in names:
                values.append(value.strip().strip("\"'"))
    return [v.encode() for v in values if len(v) >= 16]


def main() -> int:
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    files = [ROOT / p.decode() for p in tracked.split(b"\0") if p]
    files += [p for p in (ROOT / "frontend" / "dist").rglob("*") if p.is_file()]
    secrets = configured_values()
    found = []
    for path in files:
        if not path.is_file():
            continue
        body = path.read_bytes()
        kinds = [name for name, pattern in PATTERNS.items() if pattern.search(body)]
        if any(s in body for s in secrets):
            kinds.append("a configured secret value")
        found += [f"{path.relative_to(ROOT)}: {k}" for k in kinds]
    print(f"scanned {len(files)} files")
    print("\n".join(found) if found else "no secrets found")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
