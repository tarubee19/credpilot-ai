# Final implementation report (2026-12-19)

**The project is not complete against every acceptance criterion.** The application works locally end to end
without a language model. Docker Compose (criterion 18) and real-model behaviour are untested.

## 1. Implemented
FastAPI backend, PostgreSQL/pgvector schema and migrations, synthetic and SEC data, document ingestion and
versioning, hybrid retrieval, Text-to-SQL, Decimal calculation engine, policy and temporal engine, conflict
detection, LangGraph workflow with checkpoints and human review, claim verification, React dashboard,
500-case benchmark, tests, Docker and CI files, documentation.

## 2–3. Structure and architecture
[ARCHITECTURE.md](ARCHITECTURE.md).

## 4. Working end to end
Verified by tests or a browser run: login and roles, organisation isolation, assessment with citations,
data questions, document questions, policy-by-date and change questions, abstention, conflicts, upload →
draft → approve, pause and resume for review, dashboard pages, SEC import.

## 5. Datasets and licences
[DATASETS.md](DATASETS.md). SEC (US government data) imported; FinQA dev (MIT) used for retrieval.

## 6. Synthetic data
16 fictional companies, 80 statements, 48 document versions, 158 chunks, 16 loans.

## 7–9. Database, start, tests
[README.md](README.md). Tests: `pytest`.

## 10. Test results
75 passed (43 unit, 23 workflow, 9 API), 0 failed. Browser smoke passed. Migrations upgrade/downgrade/upgrade
with no model drift. Ruff clean.

## 11. Benchmark results
[EVALUATION.md](EVALUATION.md). The honest headline: on first sight of differently worded questions, the
offline parser scored **11/30 on SQL and 5/22 on conflict/abstention**. After fixing two bugs: 22/30 and
22/22, but those cases are no longer unseen. Document answers cite the right passage only 50% of the time on
paraphrases. FinQA retrieval Recall@5: 0.82 offline (n=883), 0.84 with local models (n=200).

## 12. Docker
`docker compose up -d --build --wait` — see [DEPLOYMENT.md](DEPLOYMENT.md). Never executed.

## 13. Deployment
Not deployed. No credentials or approval for any hosting.

## 14. Missing credentials
`ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. Optional SEC contact User-Agent (a generic one was accepted).

## 15. Known limitations
README "Main limitations" and EVALUATION.md "Not measured".

## 16. Incomplete
Real-LLM verification; Docker and CI runs; deployment; OCR test; Redis/Celery (deliberately omitted);
monitoring/LangSmith; user management; ConvFinQA/Spider/Spider 2.0; frontend unit tests; load testing.

## 17. Security
[SECURITY.md](SECURITY.md), including the gaps.

## 18. Commands to run next

```powershell
cd E:\credpilot-ai
.\.venv\Scripts\activate
credpilot serve
# second terminal
cd E:\credpilot-ai\frontend
$env:PATH = "E:\credpilot-ai\.tools\node-v22.24.0-win-x64;$env:PATH"
npm run dev
```
Password: `var\demo_password.txt`.

## 19. Before pushing to GitHub
1. `git log --stat` and read the diff; check the screenshots contain nothing you mind publishing.
2. `git status` shows no `.env` or `var/`.
3. Choose a licence; none has been added.
4. Commits carry your Git name and email; confirm that is what you want public.
5. The work is on `dev`; the repository has no `main` commit yet. `git push -u origin dev` (CI will run;
   the image job is the first real test of the Docker files).
6. Decide what to do with the nested empty `credpilot-ai\` folder (ignored by Git, left untouched).

## Notes on the environment
Built without Docker, Node or PostgreSQL installed. Local tools are in `.tools\` and runtime data in `var\`,
both ignored by Git. No system settings were changed. The test run used a generic SEC client name; your email
was not sent anywhere.
