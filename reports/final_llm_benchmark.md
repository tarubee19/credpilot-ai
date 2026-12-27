# Live model evaluation

## Status in this phase
**No live request was sent in this phase.** Basis: your earlier authorisation set a hard cap of 775 requests and conditions
that included free tier only; 731 were used (44 left). The only meaningful remaining work (the paraphrase set, about 114 requests,
or ConvFinQA/Spider beyond the samples) exceeds the cap, and quota availability cannot be verified from an API key. I did not
run a diagnostic. If you want more, a new explicit budget is needed.

## Results from the completed run (19–20 December 2026)
Provider Gemini, model ID `gemini-3.5-flash-lite`, free tier per your AI Studio confirmation (15 requests/min, 250,000 tokens/min,
500 requests/day). Paced at 6.5 s. Commit `0c35edb`; code and prompts not changed between dev and held-out.
| Stage | Sent | Succeeded | Failed | Input tok | Output tok |
|---|---|---|---|---|---|
| Canary | 1 | 1 | 0 | 25 | 10 |
| Dev | 286 | 259 | 27 (503) | 88,193 | 19,161 |
| Held-out test | 309 | 295 | 14 (13×503, 1×429) | 106,795 | 23,508 |
| ConvFinQA (25 dialogues, 85 turns) | 85 | 85 | 0 | 91,815 | 1,686 |
| Spider (50 questions) | 50 | 50 | 0 | 19,808 | 2,002 |
| **Total** | **731** | **690** | **41** | **306,636** | **46,367** |
One `429 RESOURCE_EXHAUSTED` at request 496 stopped the first quota day; the run resumed after the reset. No billing message.
Request latency p50/p95: dev 1.1/4.5 s, test 1.2/6.1 s. Cost is not reported by the API.

## Accuracy (cases passed; Gemini against rules)
| Category | Dev rules | Dev Gemini | Held-out rules | Held-out Gemini |
|---|---|---|---|---|
| Text-to-SQL | 51/51 | 28/51 | 17/51 (21 after repair) | 31/51 |
| Document answers | 38/39 | 12/39 | 8/39 | 3/39 |
| Numerical | 26/26 | 22/26 | 26/26 | 23/26 |
| Hybrid | 24/24 | 24/24 | 8/24 | 12/24 |
| Temporal | 22/22 | 13/22 | 22/22 | 22/22 |
| Conflicts | 9/9 | 9/9 | 5/9 | 9/9 |
| Abstention | 22/22 | 22/22 | 16/22 | 22/22 |
| **All 193** | **192** | **130** | **102** (reported before repair) | **122** |
External samples: ConvFinQA turn accuracy 0.741 (63/85); Spider result-set match 0.78 (39/50). Samples, own adapters, not comparable
with published scores.

## Caveats you should keep
- Not a fair comparison: rules were tuned on dev, Gemini prompts were not; 26 Gemini dev cases had a failed call and were not
  retried, while failed held-out requests were retried after the reset.
- The benchmark is by the application's author, machine-verified, not human-reviewed, not blind.
- Anthropic and OpenAI providers have **never been run live**.
