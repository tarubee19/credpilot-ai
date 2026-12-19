"""Build the answer as discrete claims, each tied to evidence, then verify them.

Text is assembled from verified values by code. A configured model may add a short
narrative, which is discarded if it introduces any number not already in a claim.
"""
import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..documents.rules import METRIC_PHRASES, sentences
from ..finance import calc
from ..models import Chunk, DocumentVersion
from ..policy.temporal import covers
from ..rag.embeddings import content_tokens
from ..rag.terms import expand

STATUS_WORDS = {"compliant": "Compliant", "non_compliant": "Non-compliant",
                "indeterminate": "Indeterminate", "requires_review": "Requires review"}


class Claims:
    def __init__(self):
        self.claims: list[dict] = []
        self.citations: list[dict] = []
        self._seen: dict[tuple, str] = {}

    def cite(self, key: tuple, payload: dict) -> str:
        if key not in self._seen:
            self._seen[key] = f"C{len(self.citations) + 1}"
            self.citations.append({"id": self._seen[key], **payload})
        return self._seen[key]

    def add(self, section: str, kind: str, text: str, cites=(), check: dict | None = None):
        self.claims.append({"id": f"S{len(self.claims) + 1}", "section": section, "kind": kind,
                            "text": text, "citations": list(cites), "check": check or {}})


def _doc_citation(c: Claims, chunk_id: int, quote: str, title: str, version: str, page=None) -> str:
    return c.cite(("doc", chunk_id, quote), {"type": "document", "chunk_id": chunk_id, "quote": quote,
                                             "title": title, "version": version, "page": page})


def _calc_citation(c: Claims, result: dict) -> str:
    return c.cite(("calc", result["metric"], result["fiscal_year"]),
                  {"type": "calculation", "metric": result["metric"], "fiscal_year": result["fiscal_year"],
                   "formula": result["formula"], "inputs": result["inputs"]})


def _metric_in(question: str) -> str | None:
    low = question.lower()
    return next((m for p, m in METRIC_PHRASES if re.search(p, low)), None)


def best_sentences(question: str, hits: list[dict], limit: int = 2,
                   ignore: str = "") -> list[tuple[dict, str]]:
    """The sentences that match the question best. The company's name is ignored: it
    occurs in most of a company's sentences and so says nothing about which one answers."""
    q = set(content_tokens(expand(question))) - set(content_tokens(ignore))
    scored = []
    for rank, hit in enumerate(hits):
        for pos, s in enumerate(sentences(hit["text"])):
            if s.startswith("Synthetic document") or s.startswith(hit["title"]) or len(s.split()) < 4:
                continue
            overlap = len(q & set(content_tokens(f"{s} {hit['section']}")))
            if overlap:
                scored.append((-overlap, rank, pos, hit, s))
    scored.sort(key=lambda t: t[:3])
    out, seen = [], set()
    for score, _, _, hit, s in scored:
        if score != scored[0][0]:  # weaker matches would be cited without answering
            break
        if s not in seen:
            seen.add(s)
            out.append((hit, s))
    return out[:limit]


def build(state: Mapping[str, Any]) -> dict:
    """claims + citations for whatever the workflow gathered."""
    c = Claims()
    intent = state["intent"]

    if state.get("abstain_reason"):
        c.add("Answer", "limitation", state["abstain_reason"])
        return {"claims": c.claims, "citations": c.citations}

    sql = state.get("sql")
    if sql and not sql.get("display_only"):
        if sql["status"] != "ok":
            c.add("Answer", "limitation", f"I could not answer this from the database: {sql['reason']}.")
        elif not sql["rows"] or all(v is None for row in sql["rows"] for v in row):
            c.add("Answer", "limitation", "The query ran but no matching data exists.")
        else:
            cite = c.cite(("sql",), {"type": "query", "sql": sql["sql"], "row_count": sql["row_count"]})
            for i, row in enumerate(sql["rows"][:25]):
                parts = ", ".join(f"{col.replace('_', ' ')}: {'n/a' if v is None else v}"
                                  for col, v in zip(sql["columns"], row))
                c.add("Data", "data", parts + ".", [cite], {"row": i})
            if sql["row_count"] > 25:
                c.add("Data", "limitation", f"{sql['row_count'] - 25} further rows are in the query result.")

    calcs = state.get("calculations") or []
    ok = {r["metric"]: r for r in calcs if r["status"] == "ok"}
    if intent in ("assessment", "calculation", "compliance"):
        wanted = state.get("metrics") or list(calc.SPECS)
        for r in calcs:
            if r["metric"] not in wanted:
                continue
            if r["status"] == "ok":
                currency = state["statements"][-1]["currency"]
                text = (f"{r['label']} for FY{r['fiscal_year']}: "
                        f"{calc.display(r['value'], r['unit'], currency)} ({r['formula']}).")
                c.add("Financial metrics", "calculation", text, [_calc_citation(c, r)],
                      {"metric": r["metric"], "value": r["value"], "fiscal_year": r["fiscal_year"]})
            else:
                c.add("Financial metrics", "limitation",
                      f"{r['label']} for FY{r['fiscal_year']} could not be calculated: {r['reason']}.")

    if intent == "assessment" and ok:
        growth, cash = ok.get("revenue_growth"), ok.get("operating_cash_flow_growth")
        if growth and cash and Decimal(growth["value"]) > 0 and Decimal(cash["value"]) <= -10:
            c.add("Observations", "observation",
                  f"Revenue grew {calc.display(growth['value'], 'percent')} while operating cash flow fell "
                  f"{calc.display(abs(Decimal(cash['value'])), 'percent')}: growth is not converting to cash.",
                  [_calc_citation(c, growth), _calc_citation(c, cash)])
        ocf = ok.get("operating_cash_flow")
        if ocf and Decimal(ocf["value"]) < 0:
            c.add("Observations", "observation", "Operating cash flow is negative.",
                  [_calc_citation(c, ocf)])
        wc = ok.get("working_capital")
        if wc and Decimal(wc["value"]) < 0:
            c.add("Observations", "observation", "Working capital is negative.", [_calc_citation(c, wc)])

    evaluation = state.get("evaluation")
    if evaluation:
        for f in evaluation["findings"]:
            src = f["source"]
            cite = _doc_citation(c, src["chunk_id"], src["quote"], src["title"], src["version"])
            note = f" Note: {'; '.join(f['notes'])}." if f["notes"] else ""
            c.add("Policy compliance", "policy",
                  f"{f['label']}: {STATUS_WORDS[f['status']]}. Actual {f['actual_display']}, requirement "
                  f"{f['requirement']} ({src['title']} {src['version']}).{note}", [cite],
                  {"metric": f["metric"], "status": f["status"], "chunk_id": src["chunk_id"]})
        if not evaluation["findings"]:
            c.add("Policy compliance", "limitation",
                  f"No approved lending policy applies on {evaluation['as_of']}; compliance is indeterminate.")

    if evaluation and state["company"].get("is_synthetic") is False:
        c.add("Policy compliance", "limitation",
              "These figures come from SEC filings but the lending policies are synthetic test documents, "
              "so this compliance result is illustrative only.")

    resolved = state.get("resolved")
    if intent == "policy_question" and resolved:
        metric = _metric_in(state["question"])
        rows = [r for r in [*resolved["rules"], *resolved["guidance"]] if r["metric"] == metric]
        for r in rows:
            cite = _doc_citation(c, r["chunk_id"], r["quote"], r["title"], r["version"])
            c.add("Answer", "policy",
                  f"On {resolved['as_of']}, {r['title']} {r['version']} (effective {r['effective_from']}) "
                  f"states: \"{r['quote']}\"", [cite], {"chunk_id": r["chunk_id"]})
        if not rows:
            c.add("Answer", "limitation",
                  f"No approved policy in force on {resolved['as_of']} sets a threshold for this.")

    if intent == "policy_change" and resolved:
        _changes(c, state)

    if intent == "document_question":
        chosen = best_sentences(state["question"], state.get("evidence") or [],
                                ignore=(state.get("company") or {}).get("name", ""))
        for hit, sentence in chosen:
            cite = _doc_citation(c, hit["chunk_id"], sentence, hit["title"], hit["version"], hit["page"])
            c.add("Answer", "document", f"{hit['title']} ({hit['version']}): {sentence}", [cite],
                  {"chunk_id": hit["chunk_id"]})
        if not chosen:
            c.add("Answer", "limitation",
                  "I found no approved document that answers this question, so I am not answering it.")
    elif intent in ("assessment", "compliance"):
        for hit in [h for h in state.get("evidence") or [] if h["doc_type"] == "annual_report"
                    and h["section"].startswith("Management")][:1]:
            quote = sentences(hit["text"])[0]
            cite = _doc_citation(c, hit["chunk_id"], quote, hit["title"], hit["version"], hit["page"])
            c.add("Company commentary", "document", f"Management states: {quote}", [cite],
                  {"chunk_id": hit["chunk_id"]})

    for x in state.get("conflicts") or []:
        cites = []
        if x["detail"].get("chunk_id"):
            cites = [c.cite(("conflict", x["detail"]["chunk_id"], x["type"]),
                            {"type": "chunk", "chunk_id": x["detail"]["chunk_id"]})]
        c.add("Conflicts and data quality", "conflict", x["message"], cites, {"type": x["type"]})

    if state.get("excluded"):
        c.add("Conflicts and data quality", "limitation",
              f"{len(state['excluded'])} passage(s) containing instructions aimed at an AI system were "
              "excluded from the evidence.")
    for err in state.get("errors") or []:
        c.add("Conflicts and data quality", "limitation", f"A step failed and its output is missing: {err}")
    return {"claims": c.claims, "citations": c.citations}


def _changes(c: Claims, state: Mapping[str, Any]) -> None:
    """Rule differences between consecutive states of the policy up to the as-of date."""
    history = state.get("history") or []
    metric = _metric_in(state["question"])
    found = False
    for before, after in zip(history, history[1:]):
        old = {(r["metric"], r["industry"]): r for r in before["rules"]}
        for r in after["rules"]:
            prev = old.get((r["metric"], r["industry"]))
            if metric and r["metric"] != metric:
                continue
            if prev and (prev["threshold"], prev["operator"]) == (r["threshold"], r["operator"]):
                continue
            found = True
            cites = [_doc_citation(c, r["chunk_id"], r["quote"], r["title"], r["version"])]
            was = "new requirement"
            if prev:
                cites.append(_doc_citation(c, prev["chunk_id"], prev["quote"], prev["title"],
                                           prev["version"]))
                was = f"previously {prev['threshold']}"
            c.add("Policy changes", "policy",
                  f"From {after['as_of']}: {calc.SPECS[r['metric']].label} threshold {r['threshold']} "
                  f"({was}), per {r['title']} {r['version']}.", cites, {"chunk_id": r["chunk_id"]})
    if not found:
        c.add("Answer", "limitation", f"No threshold change is recorded up to {state['as_of']}.")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def verify(db: Session, org_id: int, state: Mapping[str, Any]) -> dict:
    """Re-check every claim against the source of truth; drop what does not hold."""
    cites = {x["id"]: x for x in state["citations"]}
    as_of = date.fromisoformat(state["as_of"])
    statements = state.get("statements") or []
    kept, rejected = [], []

    def problem(claim: dict) -> str | None:
        kind = claim["kind"]
        if kind in ("limitation", "conflict"):
            return None
        if not claim["citations"]:
            return "no citation"
        for cid in claim["citations"]:
            cite = cites.get(cid)
            if cite is None:
                return "citation does not exist"
            if cite["type"] == "document":
                chunk = db.get(Chunk, cite["chunk_id"])
                if chunk is None or chunk.org_id != org_id:
                    return "cited passage does not exist"
                if _norm(cite["quote"]) not in _norm(chunk.text):
                    return "quote is not in the cited passage"
                version = db.get(DocumentVersion, chunk.version_id)
                if version is None or version.approval_status != "approved":
                    return "cited document is not approved"
                if kind == "policy" and state["intent"] != "policy_change" and not covers(version, as_of):
                    return "cited policy version does not apply on the date"
            elif cite["type"] == "calculation":
                current = [s for s in statements if s["is_current"]]
                fresh = next(iter(calc.calculate_all(current, cite["fiscal_year"], [cite["metric"]])), None)
                stated = next((x for x in state["calculations"] if x["metric"] == cite["metric"]), None)
                if fresh is None or fresh.status != "ok" or stated is None or str(fresh.value) != stated["value"]:
                    return "calculation does not reproduce"
        if kind == "policy" and state.get("evaluation") and "status" in claim["check"]:
            finding = next(f for f in state["evaluation"]["findings"]
                           if f["metric"] == claim["check"]["metric"])
            if finding["actual"] is not None:
                value, limit = Decimal(finding["actual"]), Decimal(finding["threshold"])
                passes = {">=": value >= limit, "<=": value <= limit, ">": value > limit,
                          "<": value < limit}[finding["operator"]]
                if passes != (finding["status"] == "compliant") and not (passes and finding["notes"]):
                    return "status contradicts the numbers"
        return None

    for claim in state["claims"]:
        why = problem(claim)
        (rejected.append({**claim, "rejected_because": why}) if why else kept.append(claim))
    checked = sum(1 for x in state["claims"] if x["kind"] not in ("limitation", "conflict"))
    return {"claims": kept, "rejected_claims": rejected,
            "verification": {"claims_checked": checked, "claims_rejected": len(rejected)}}


def evidence_quality(state: Mapping[str, Any]) -> dict:
    """A categorical judgement with reasons. Deliberately not a probability."""
    reasons = []
    supported = [c for c in state["claims"] if c["kind"] not in ("limitation", "conflict")]
    if state.get("abstain_reason") or not supported:
        return {"level": "insufficient", "reasons": ["no supported claim answers the question"]}
    if state.get("rejected_claims"):
        reasons.append("some statements failed verification and were removed")
    if any(x["severity"] == "high" for x in state.get("conflicts") or []):
        reasons.append("unresolved high-severity data conflicts")
    if any(r["status"] != "ok" for r in state.get("calculations") or []):
        reasons.append("some metrics could not be calculated")
    if state.get("errors"):
        reasons.append("a workflow step failed")
    return {"level": "partial" if reasons else "sufficient", "reasons": reasons}


def numbers_in(text: str) -> set[str]:
    return {f"{float(x.replace(',', '')):g}" for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _mode_note(m: dict) -> str:
    if m["mode"] == "rules":
        return "Rule-based mode: no language model was used."
    used = ", ".join(s.replace("_", " ") for s in m["steps"]) or "nothing"
    note = f"Live model mode ({m['provider']} {m['model']}). Model used for: {used}."
    if m["failures"]:
        failed = "; ".join(f"{f['step'].replace('_', ' ')}: {f['error']}" for f in m["failures"])
        note = f"DEGRADED: part of the model's work failed or was rejected ({failed}). {note}"
    return note


def render(state: Mapping[str, Any]) -> str:
    lines: list[str] = []
    name = (state.get("company") or {}).get("name")
    if state["intent"] in ("assessment", "compliance") and name:
        lines.append(f"# Credit assessment support: {name}")
        if state.get("evaluation"):
            lines.append(f"**Overall policy status: {STATUS_WORDS[state['evaluation']['overall']]}** "
                         f"(policy in force on {state['as_of']}, figures for FY{state['fiscal_year']})")
    if state.get("narrative"):
        lines += ["", f"## Summary (written by {state['llm']['model']})", state["narrative"]]
    section = None
    for claim in state["claims"]:
        if claim["section"] != section:
            section = claim["section"]
            lines += ["", f"## {section}"]
        refs = f" [{', '.join(claim['citations'])}]" if claim["citations"] else ""
        lines.append(f"- {claim['text']}{refs}")
    quality = state.get("evidence_quality")
    if quality:
        why = f": {'; '.join(quality['reasons'])}" if quality["reasons"] else ""
        lines += ["", f"_Evidence quality: {quality['level']}{why}. Decision support only; "
                      "a credit officer makes any lending decision._"]
    if state.get("llm"):
        lines += ["", f"_{_mode_note(state['llm'])}_"]
    return "\n".join(lines).strip()
