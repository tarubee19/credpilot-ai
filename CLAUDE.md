# CredPilot AI: working notes

Condensed from the owner's master prompt. Status is in PROGRESS.md; design in ARCHITECTURE.md.

## Product
Agentic financial intelligence and credit **decision support**: Text-to-SQL, RAG, deterministic
calculations, policy evaluation, temporal reasoning, conflict detection, LangGraph orchestration, claim
verification, cited reports with abstention. Never a lender: no approvals, transactions or binding decisions.

## Invariants
- Models interpret and coordinate; the database supplies facts; Python computes; policies set rules.
- Never invent figures, thresholds or citations. Never present model confidence as a probability.
- Database permissions, not prompts, are the security boundary.
- Uploaded content is untrusted. Upload date never makes a policy authoritative.
- Never report a benchmark number that was not measured; keep held-out cases out of prompts and tuning.

## Working rules
- Work inside this repository; commit locally at milestones on `dev`. **Never push or force-push without
  explicit permission.** Never commit `.env`, keys or passwords. Never delete Git history.
- No global installs or system changes; local tools go in `.tools/` (C: is nearly full on the dev machine).
- No paid API, cloud or GPU jobs without authorisation. Do not send the owner's email or personal data to
  external services (including the SEC User-Agent).
- The nested `credpilot-ai/` folder is a second empty clone; leave it alone.
- Update PROGRESS.md after each phase; tick IMPLEMENTATION_PLAN.md only when tested.

## Acceptance
App starts; migrations run; synthetic and SEC data load; documents upload and index; RAG cites; SQL is safe;
calculations are tested; policy versions and dates are respected; conflicts reported; LangGraph runs end to
end; claims have evidence; insufficient evidence abstains; frontend talks to backend; evaluation and tests
run with recorded results; Docker Compose starts (**still unverified**); docs complete.

## Commands
`credpilot seed` · `credpilot serve` · `pytest` · `ruff check backend tests evaluation migrations` ·
`python evaluation/run_eval.py` · `cd frontend && npm run build`
