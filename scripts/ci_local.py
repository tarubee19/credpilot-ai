"""Run the CI checks on this machine (no containers). Steps that need no database run in parallel.

    python scripts/ci_local.py            everything except the model-free benchmarks
"""
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
NODE = next((ROOT / ".tools").glob("node-*"), None)
TESTS = {"units": ["tests/test_units.py", "tests/test_public_adapters.py", "tests/test_pacing.py",
                   "tests/test_ops.py", "tests/test_sql_paraphrase.py"],
         "workflow": ["tests/test_workflow.py", "tests/test_benchmark.py"],
         "api": ["tests/test_llm.py", "tests/test_api.py"],
         "accounts": ["tests/test_accounts.py"],
         "documents": ["tests/test_documents_ocr.py"]}


def run(name: str, command: list[str], cwd: Path = ROOT, env: dict | None = None):
    started = time.monotonic()
    merged = {**os.environ, "PYTHONIOENCODING": "utf-8", "CREDPILOT_LLM_PROVIDER": "mock", **(env or {})}
    if NODE:
        merged["PATH"] = f"{NODE}{os.pathsep}{merged['PATH']}"
    executable = shutil.which(command[0], path=merged["PATH"]) or command[0]
    done = subprocess.run([executable, *command[1:]], cwd=cwd, env=merged, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    lines = (done.stdout + done.stderr).strip().splitlines()
    return name, done.returncode, time.monotonic() - started, lines


def main() -> int:
    front = ROOT / "frontend"
    jobs = [
        ("ruff", [PY, "-m", "ruff", "check", "backend", "tests", "evaluation", "migrations", "scripts"]),
        ("mypy", [PY, "-m", "mypy"]),
        ("backend build", [PY, "-m", "pip", "wheel", ".", "--no-deps", "-q", "-w", "var/wheel"]),
        ("benchmark integrity", [PY, "evaluation/independent/build.py", "--check"]),
        ("frontend lint", ["npm", "run", "lint"], front),
        ("frontend types and build", ["npm", "run", "build"], front),
        ("frontend audit", ["npm", "audit", "--audit-level=high"], front),
    ]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(run, *job) for job in jobs]
        futures += [pool.submit(run, f"tests: {n}", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *f],
                                ROOT, {"CREDPILOT_TEST_DB": f"cp_ci_{n}"}) for n, f in TESTS.items()]
        results = [f.result() for f in futures]
    results.append(run("end-to-end scenarios", [PY, "evaluation/e2e/run.py"]))
    results.append(run("secret scan", [PY, "scripts/check_secrets.py"]))  # after the build exists
    for name, code, seconds, lines in results:
        summary = next((ln for ln in reversed(lines) if "passed" in ln or "failed" in ln),
                       lines[-1] if lines else "")
        print(f"{'PASS' if code == 0 else 'FAIL'}  {name:26} {seconds:6.1f}s  {summary[:90]}")
        if code:
            print("\n".join(lines[-25:]))
    return 1 if any(code for _, code, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
