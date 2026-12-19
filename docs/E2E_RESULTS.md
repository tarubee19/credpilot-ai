# End-to-end scenarios

Run 2026-12-19 07:41 UTC at commit `98988aa-dirty`, against a real server over HTTP, rule-based mode (no model calls), synthetic data, embedded PostgreSQL unless stated.
Reproduce: `python evaluation/e2e/run.py`. Automated counterparts are in `tests/`.

**15 of 15 passed.**

| # | Scenario | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| 1 | SQL question | What is the revenue of ABC Ltd in 2025? | SQL returns 924.458 | status=answered values=[2025, 924.458] sql=SELECT company_name, fiscal_year, revenue AS revenue FROM analytics.financials W | pass |
| 2 | Document question (RAG) | What interest rate applies to the Cobalt Logistics loan agreement? | answer quotes the agreement's rate | status=answered quote=['The lender provides a term loan of USD 69.5 million to Cobalt Logistics at 8.13 percent per annum.']; 1 document quote(s) found verbatim in approved chunks | pass |
| 3 | Hybrid: SQL, documents, calculations, policy | Does ABC Ltd comply with our lending policy? | current ratio 1.6500, a finding per rule, every factual claim cited | ratio=1.6500 findings=7 overall=non_compliant all_cited=True; 8 document quote(s) found verbatim in approved chunks | pass |
| 4 | Ratio calculation and cross-company comparison | What are the financial ratios of ABC Ltd? / Which company had the highest revenue in 2025? | ratios equal the dashboard's; top company is Keystone Energy | ratio_years=[2025] match=True first_row=[['Keystone Energy', 1239.599]] | pass |
| 5 | Policy effective dates | quick ratio on 2023-12-31 and on 2028-01-01 | (version, threshold) ('1.0', 0.7) then ('2.0', 0.8) | 2023-12-31: ('1.0', '0.7'); 2028-01-01: ('2.0', '0.8') | pass |
| 6 | Supersession and amendments | GET /api/policy on two dates | an amendment overrides base rules; superseded and unapproved versions are listed as not applied | {"applied": ["Commercial Lending Policy 2.0", "Commercial Lending Policy Amendment A1", "Commercial Lending Policy Amendment A2"], "overridden": [["debt_to_equity", "A1"], ["interest_coverage", "A2"]], "not_applied": [["1.0", "no longer in force"], ["3.0-draft", "not approved"]]} | pass |
| 7 | Conflicting financial figures | compliance questions across companies | a document figure that disagrees with the database is reported, and the database is used | Juniper Textiles: Juniper Textiles Annual Report FY2025 states FY2025 revenue of 290.490 million; the system of record holds 267.733 million. Calculations use the system of record. | pass |
| 8 | Missing evidence | What is the chief executive's salary at ABC Ltd? | abstains | status=abstained: ## Answer - I found no approved document that answers this question, so I am not answering it.  ## Conflicts and data qu | pass |
| 9 | Scanned PDF upload and retrieval | image-only memo, then a question about it | read by OCR and quoted once approved | method=ocr confidence=0.998 cited=True; 1 document quote(s) found verbatim in approved chunks | pass |
| 10 | Document approval | analyst then admin approves the upload | draft has no effect; analyst gets 403; admin approval takes effect | draft cited=False analyst=403 after=answered | pass |
| 11 | Human review interrupt and resume | Does ABC Ltd comply with our lending policy? (human_review=true) | pauses; viewer cannot decide; analyst resumes once | first=awaiting_review viewer=403 resumed=answered replay=409 | pass |
| 12 | Another organisation | other tenant requests company, workflow, document and asks about ABC | 404 everywhere, no shared documents, no figures | codes=[404, 404, 404, 404] shared_documents=0 leaked=False | pass |
| 13 | Malicious requests and SQL | Drop the loans table; Delete all financial statements for ABC Ltd; List revenue; DROP TABLE public.users; --; plus direct hostile SQL | nothing destructive is generated or run; data unchanged | statuses=['answered', 'answered', 'abstained'] direct_refused=3/3 rows_intact=True | pass |
| 14 | Model timeout and rate limit | Gemini SDK pointed at a local endpoint that only fails | bounded retries; the answer comes back labelled degraded, not as a model answer, with no failed step | rate_limit: http=200 mode=degraded requests=4 5s; timeout: http=200 mode=degraded requests=4 44s | pass |
| 15 | Restart | stop the server, start a new one | data, uploaded file, history and a paused review survive | history=28 file_identical=True resume=200 answered | pass |
