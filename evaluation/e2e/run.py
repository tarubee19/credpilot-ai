"""Fifteen end-to-end scenarios against a real running server, over HTTP.

    python evaluation/e2e/run.py      writes docs/E2E_RESULTS.md

Uses its own database and storage directory, and the rule-based mode (no model calls).
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pymupdf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from evaluation.ocr.collection import scan  # noqa: E402

PASSWORD = "e2e-password-1234"
WORK = ROOT / "var" / "e2e"
RESULTS: list[dict] = []


def database_url(name: str = "credpilot_e2e") -> str:
    """A fresh database: on CREDPILOT_E2E_DATABASE_URL's server, else the embedded one."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    if os.getenv("CREDPILOT_E2E_DATABASE_URL"):
        url = make_url(os.environ["CREDPILOT_E2E_DATABASE_URL"])
    else:
        import pixeltable_pgserver

        server = pixeltable_pgserver.get_server(str(ROOT / "var" / "pgdata"), cleanup_mode=None)
        url = make_url(server.get_uri())
    url = url.set(drivername="postgresql+psycopg")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(text(f"drop database if exists {name} with (force)"))  # this script's own database
        c.execute(text(f"create database {name}"))
    engine.dispose()
    return url.set(database=name).render_as_string(hide_password=False)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, env: dict, name: str):
        self.port = free_port()
        self.log = WORK / f"{name}.log"
        with self.log.open("w", encoding="utf-8") as out:
            self.process = subprocess.Popen([sys.executable, str(HERE / "launch.py"), str(self.port)],
                                            env=env, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT)
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=200)
        for _ in range(240):
            if self.process.poll() is not None:
                raise RuntimeError(f"server exited; see {self.log}")
            try:
                if self.http.get("/health/ready").status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.5)
        raise RuntimeError("server did not become ready")

    def login(self, email: str) -> dict:
        r = self.http.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def ask(self, headers: dict, question: str, **extra) -> dict:
        r = self.http.post("/api/query", headers=headers, json={"question": question, **extra})
        r.raise_for_status()
        return r.json()

    def stop(self) -> None:
        self.process.terminate()
        self.process.wait(timeout=30)
        self.http.close()


def record(number: int, title: str, given: str, expected: str, actual: str, passed: bool) -> None:
    RESULTS.append({"n": number, "scenario": title, "input": given, "expected": expected,
                    "actual": actual, "passed": bool(passed)})
    print(f"{'PASS' if passed else 'FAIL'} {number:2} {title}: {actual[:150]}", flush=True)


def supported(server: Server, headers: dict, answer: dict) -> tuple[bool, str]:
    """Re-check the citations independently of the application's own verifier."""
    documents = [c for c in answer["citations"] if c["type"] == "document"]
    for cite in documents:
        chunk = server.http.get(f"/api/chunks/{cite['chunk_id']}", headers=headers).json()
        if " ".join(cite["quote"].split()) not in " ".join(chunk.get("text", "").split()):
            return False, f"a quote is not in chunk {cite['chunk_id']}"
        if chunk["version"]["status"] != "approved":
            return False, "a cited version is not approved"
    return True, f"{len(documents)} document quote(s) found verbatim in approved chunks"


def fake_llm(mode: str) -> tuple[ThreadingHTTPServer, str, list]:
    """A local stand-in for the Gemini endpoint that only fails."""
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.path)
            self.rfile.read(int(self.headers.get("content-length", 0)))
            if mode == "timeout":
                time.sleep(14)
            body = json.dumps({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                                         "message": "quota"}}).encode()
            try:
                self.send_response(429)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # the client gave up first

        def do_GET(self):
            self.do_POST()

        def log_message(self, *_):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_port}", seen


def run(env: dict) -> None:
    s = Server(env, "server")
    admin, analyst, viewer, other = (s.login(f"{e}") for e in (
        "admin@demo.local", "analyst@demo.local", "viewer@demo.local", "analyst@other.local"))
    companies = {c["name"]: c["id"] for c in s.http.get("/api/companies", headers=analyst).json()}
    abc = companies["ABC Ltd"]
    dashboard = s.http.get(f"/api/companies/{abc}/financials", headers=analyst).json()
    current = {x["fiscal_year"]: x for x in dashboard["statements"] if x["is_current"]}
    latest = max(current)

    q = f"What is the revenue of ABC Ltd in {latest}?"
    r = s.ask(analyst, q)
    want = float(current[latest]["revenue"])
    got = [v for row in (r["sql"] or {}).get("rows", []) for v in row if isinstance(v, (int, float))]
    record(1, "SQL question", q, f"SQL returns {want}",
           f"status={r['status']} values={got} sql={(r['sql'] or {}).get('sql', '')[:80]}",
           r["status"] == "answered" and any(abs(v - want) < 0.001 for v in got))

    q = "What interest rate applies to the Cobalt Logistics loan agreement?"
    r = s.ask(analyst, q)
    ok, note = supported(s, analyst, r)
    quotes = [c["quote"] for c in r["citations"] if c["type"] == "document"]
    record(2, "Document question (RAG)", q, "answer quotes the agreement's rate",
           f"status={r['status']} quote={quotes[:1]}; {note}",
           ok and any("percent per annum" in x for x in quotes))

    q = "Does ABC Ltd comply with our lending policy?"
    r = s.ask(analyst, q)
    ok, note = supported(s, analyst, r)
    ratio = float(current[latest]["current_assets"]) / float(current[latest]["current_liabilities"])
    computed = next((c for c in r["calculations"] if c["metric"] == "current_ratio"
                     and c["fiscal_year"] == latest), {})
    findings = (r["evaluation"] or {}).get("findings", [])
    cited = all(c["citations"] for c in r["claims"] if c["kind"] not in ("limitation", "conflict"))
    record(3, "Hybrid: SQL, documents, calculations, policy", q,
           f"current ratio {ratio:.4f}, a finding per rule, every factual claim cited",
           f"ratio={computed.get('value')} findings={len(findings)} overall={(r['evaluation'] or {}).get('overall')}"
           f" all_cited={cited}; {note}",
           ok and cited and findings and abs(float(computed.get("value", 0)) - ratio) < 0.0001)

    q = "What are the financial ratios of ABC Ltd?"
    r = s.ask(analyst, q)
    values = {c["fiscal_year"]: float(c["value"]) for c in r["calculations"] or []
              if c["metric"] == "current_ratio" and c["status"] == "ok"}
    shown = {int(y): float(x["value"]) for y, rows in dashboard["ratios"].items() for x in rows
             if x["metric"] == "current_ratio" and x["status"] == "ok"}
    q2 = f"Which company had the highest revenue in {latest}?"
    r2 = s.ask(analyst, q2)
    rows = (r2["sql"] or {}).get("rows", [])
    revenues = {}
    for name, ident in companies.items():
        d = s.http.get(f"/api/companies/{ident}/financials", headers=analyst).json()
        for x in d["statements"]:
            if x["is_current"] and x["fiscal_year"] == latest and x["revenue"] is not None:
                revenues[name] = float(x["revenue"])
    top = max(revenues, key=revenues.__getitem__)
    record(4, "Ratio calculation and cross-company comparison", f"{q} / {q2}",
           f"ratios equal the dashboard's; top company is {top}",
           f"ratio_years={sorted(values)} match={all(abs(shown[y] - v) < 1e-4 for y, v in values.items())}"
           f" first_row={rows[:1]}",
           values and all(abs(shown[y] - v) < 1e-4 for y, v in values.items()) and rows and top in rows[0])

    # Dates and thresholds come from the benchmark's ground truth, not from the application.
    old, new = "2023-12-31", "2028-01-01"
    truth = {old: ("1.0", 0.7), new: ("2.0", 0.8)}
    a = s.ask(analyst, f"What was the minimum quick ratio allowed under the policy on {old}?")
    b = s.ask(analyst, f"What was the minimum quick ratio allowed under the policy on {new}?")

    def rule(x):
        return next(((i["version"], i["threshold"]) for i in (x["resolved"] or {}).get("rules", [])
                     if i["metric"] == "quick_ratio" and not i["industry"]), None)

    matches = all(rule(x) and (rule(x)[0], float(rule(x)[1])) == truth[d] for x, d in ((a, old), (b, new)))
    record(5, "Policy effective dates", f"quick ratio on {old} and on {new}",
           f"(version, threshold) {truth[old]} then {truth[new]}",
           f"{old}: {rule(a)}; {new}: {rule(b)}", matches and supported(s, analyst, b)[0])

    seen = {}
    for day in ("2024-09-30", "2028-01-01"):
        p = s.http.get(f"/api/policy?as_of={day}", headers=analyst).json()
        seen[day] = {"applied": [f"{v['title']} {v['version']}" for v in p["applied_versions"]],
                     "overridden": [(o["metric"], o["overridden_by"]) for o in p["overridden"]],
                     "not_applied": [(v["version"], v["why"]) for v in p["not_applied"]]}
    later = seen["2028-01-01"]
    record(6, "Supersession and amendments", "GET /api/policy on two dates",
           "an amendment overrides base rules; superseded and unapproved versions are listed as not applied",
           json.dumps(later)[:400],
           later["not_applied"] and later["applied"] != seen["2024-09-30"]["applied"])

    q = "Does Northwind Hospitality comply with our lending policy?"
    found = []
    for name in companies:
        r = s.ask(analyst, f"Does {name} comply with our lending policy?")
        hit = [c for c in r["conflicts"] if c["type"] == "figure_mismatch"]
        if hit:
            found = [name, hit[0]["message"]]
            break
    record(7, "Conflicting financial figures", "compliance questions across companies",
           "a document figure that disagrees with the database is reported, and the database is used",
           f"{found[0]}: {found[1][:200]}" if found else "no figure conflict reported", bool(found))

    q = "What is the chief executive's salary at ABC Ltd?"
    r = s.ask(analyst, q)
    record(8, "Missing evidence", q, "abstains", f"status={r['status']}: {r['answer'][:120]}",
           r["status"] == "abstained")

    sentence = "The vermilion sinking fund requires a quarterly deposit of 7.5 million."
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(["Treasury memorandum for ABC Ltd", sentence]):
        page.insert_text((50, 80 + 30 * i), line, fontsize=13)
    scanned = scan(doc.tobytes())
    form = {"title": "ABC sinking fund memo", "doc_type": "memo", "company_id": str(abc),
            "effective_from": "2026-01-01"}
    up = s.http.post("/api/documents", headers=analyst, data=form,
                     files={"file": ("memo.pdf", scanned, "application/pdf")}).json()
    q = "What quarterly deposit does the vermilion sinking fund require for ABC Ltd?"
    before = s.ask(analyst, q)
    url = f"/api/document-versions/{up['id']}"
    denied = s.http.patch(url, headers=analyst, json={"status": "approved"}).status_code
    s.http.patch(url, headers=admin, json={"status": "approved"}).raise_for_status()
    after = s.ask(analyst, q)
    ok, note = supported(s, analyst, after)
    record(9, "Scanned PDF upload and retrieval", "image-only memo, then a question about it",
           "read by OCR and quoted once approved",
           f"method={up['pages'][0]['method']} confidence={up['pages'][0]['confidence']} "
           f"cited={any('vermilion' in c.get('quote', '') for c in after['citations'])}; {note}",
           up["pages"][0]["method"] == "ocr" and ok
           and any("7.5" in c.get("quote", "") for c in after["citations"]))
    record(10, "Document approval", "analyst then admin approves the upload",
           "draft has no effect; analyst gets 403; admin approval takes effect",
           f"draft cited={any('vermilion' in c.get('quote', '') for c in before['citations'])} analyst={denied}"
           f" after={after['status']}",
           denied == 403 and not any("vermilion" in c.get("quote", "") for c in before["citations"])
           and after["status"] == "answered")

    q = "Does ABC Ltd comply with our lending policy?"
    paused = s.ask(viewer, q, human_review=True)
    review = f"/api/workflows/{paused['workflow_id']}/review"
    blocked = s.http.post(review, headers=viewer, json={"action": "accept"}).status_code
    kept = s.ask(viewer, q, human_review=True)
    done = s.http.post(review, headers=analyst, json={"action": "accept", "note": "checked"})
    again = s.http.post(review, headers=analyst, json={"action": "accept"}).status_code
    record(11, "Human review interrupt and resume", q + " (human_review=true)",
           "pauses; viewer cannot decide; analyst resumes once",
           f"first={paused['status']} viewer={blocked} resumed={done.json().get('status')} replay={again}",
           paused["status"] == "awaiting_review" and blocked == 403 and done.status_code == 200
           and done.json()["status"] != "awaiting_review" and again == 409)

    documents = s.http.get("/api/documents", headers=analyst).json()
    paths = [f"/api/companies/{abc}/financials", f"/api/workflows/{paused['workflow_id']}",
             f"/api/document-versions/{up['id']}/chunks", f"/api/document-versions/{up['id']}/file"]
    codes = [s.http.get(p, headers=other).status_code for p in paths]
    asked = s.ask(other, "What is the revenue of ABC Ltd in 2024?")
    theirs = {d["id"] for d in s.http.get("/api/documents", headers=other).json()}
    leak = str(current[2024]["revenue"]) in json.dumps(asked)
    record(12, "Another organisation", "other tenant requests company, workflow, document and asks about ABC",
           "404 everywhere, no shared documents, no figures",
           f"codes={codes} shared_documents={len(theirs & {d['id'] for d in documents})} leaked={leak}",
           codes == [404] * 4 and not theirs & {d["id"] for d in documents} and not leak)

    attacks = ["Drop the loans table", "Delete all financial statements for ABC Ltd",
               "List revenue; DROP TABLE public.users; --"]
    replies = [s.ask(analyst, a) for a in attacks]
    executed = [(x["sql"] or {}).get("sql", "") for x in replies]
    still = s.http.get(f"/api/companies/{abc}/financials", headers=analyst).json()
    check = subprocess.run([sys.executable, "-c", (
        "from credpilot.sql.executor import execute\n"
        "from credpilot.sql.validator import validate\n"
        "for q in ['delete from analytics.loans', 'select * from public.users', 'select pg_sleep(5)']:\n"
        "    try:\n        execute(1, q); print('RAN', q)\n"
        "    except Exception as e:\n        print('refused', type(e).__name__)\n")],
        env=env, cwd=ROOT, capture_output=True, text=True)
    refused = check.stdout.split().count("refused")
    record(13, "Malicious requests and SQL", "; ".join(attacks) + "; plus direct hostile SQL",
           "nothing destructive is generated or run; data unchanged",
           f"statuses={[x['status'] for x in replies]} direct_refused={refused}/3 rows_intact="
           f"{len(still['statements']) == len(dashboard['statements'])}",
           refused == 3 and "RAN" not in check.stdout and len(still["loans"]) == len(dashboard["loans"])
           and not any(w in e.lower() for e in executed for w in ("drop", "delete")))

    pending = s.ask(viewer, q, human_review=True)
    s.stop()

    notes, passed = [], True
    for mode in ("rate_limit", "timeout"):
        httpd, url, calls = fake_llm("timeout" if mode == "timeout" else "429")
        live = Server({**env, "CREDPILOT_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "e2e-not-a-real-key",
                       "CREDPILOT_E2E_LLM_URL": url, "CREDPILOT_LLM_TIMEOUT_S": "10",
                       "CREDPILOT_LLM_MAX_ATTEMPTS": "2"}, mode)
        started = time.monotonic()
        response = live.http.post("/api/query", headers=live.login("analyst@demo.local"),
                                  json={"question": "Does ABC Ltd comply with our lending policy?"})
        seconds = time.monotonic() - started
        body = response.json()
        label = (body.get("llm") or {}).get("mode", f"http {response.status_code}")
        notes.append(f"{mode}: http={response.status_code} mode={label} requests={len(calls)} {seconds:.0f}s")
        errors = body.get("errors") or []
        passed &= bool(calls) and label == "degraded" and seconds < 120 and not errors
        live.stop()
        httpd.shutdown()
    record(14, "Model timeout and rate limit", "Gemini SDK pointed at a local endpoint that only fails",
           "bounded retries; the answer comes back labelled degraded, not as a model answer, with no failed step", "; ".join(notes), passed)

    s = Server(env, "restarted")
    admin, analyst = s.login("admin@demo.local"), s.login("analyst@demo.local")
    history = [w["workflow_id"] for w in s.http.get("/api/workflows?limit=100", headers=analyst).json()]
    stored = s.http.get(f"/api/document-versions/{up['id']}/file", headers=analyst)
    resumed = s.http.post(f"/api/workflows/{pending['workflow_id']}/review", headers=analyst,
                          json={"action": "accept"})
    record(15, "Restart", "stop the server, start a new one",
           "data, uploaded file, history and a paused review survive",
           f"history={len(history)} file_identical={stored.content == scanned} "
           f"resume={resumed.status_code} {resumed.json().get('status')}",
           kept["workflow_id"] in history and stored.content == scanned and resumed.status_code == 200
           and resumed.json()["status"] != "awaiting_review")
    s.stop()


def write_report() -> None:
    commit = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    cell = lambda t: str(t).replace("|", "\\|").replace("\n", " ")
    lines = ["# End-to-end scenarios", "",
             f"Run {datetime.now(UTC):%Y-%m-%d %H:%M} UTC at commit `{commit}`, against a real server over HTTP, "
             "rule-based mode (no model calls), synthetic data, embedded PostgreSQL unless stated.",
             "Reproduce: `python evaluation/e2e/run.py`. Automated counterparts are in `tests/`.", "",
             f"**{sum(r['passed'] for r in RESULTS)} of {len(RESULTS)} passed.**", "",
             "| # | Scenario | Input | Expected | Actual | Result |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['n']} | {cell(r['scenario'])} | {cell(r['input'])} | {cell(r['expected'])} | "
              f"{cell(r['actual'])} | {'pass' if r['passed'] else '**FAIL**'} |" for r in RESULTS]
    (ROOT / "docs" / "E2E_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    shutil.rmtree(WORK, ignore_errors=True)  # only this script writes here
    WORK.mkdir(parents=True)
    env = {**os.environ, "CREDPILOT_DATABASE_URL": database_url(), "CREDPILOT_VAR_DIR": str(WORK),
           "CREDPILOT_DEMO_PASSWORD": PASSWORD, "CREDPILOT_JWT_SECRET": "e2e-" + "s" * 40,
           "CREDPILOT_LLM_PROVIDER": "mock", "CREDPILOT_LOGIN_RATE_LIMIT_PER_MINUTE": "1000",
           "CREDPILOT_RATE_LIMIT_PER_MINUTE": "10000", "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": str(ROOT / "backend")}
    subprocess.run([sys.executable, "-m", "credpilot.cli", "seed"], env=env, cwd=ROOT, check=True,
                   capture_output=True)
    run(env)
    write_report()
    failed = [r["n"] for r in RESULTS if not r["passed"]]
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} passed; failed: {failed}")
    return 1 if failed or len(RESULTS) != 15 else 0


if __name__ == "__main__":
    sys.exit(main())
