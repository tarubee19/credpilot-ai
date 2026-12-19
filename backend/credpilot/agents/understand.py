"""Query understanding: intent, companies, dates and the capabilities needed.

The deterministic classifier is the default. With a model configured, the model
proposes the same structure and its output is validated against known values.
"""
import calendar
import re
from datetime import date

from ..documents.rules import METRIC_PHRASES
from ..llm import provider as llm
from ..sql.rules_generator import find_metric

PLANS = {
    "assessment": ["financial_data", "retrieval", "calculation", "policy", "conflicts"],
    "compliance": ["financial_data", "retrieval", "calculation", "policy", "conflicts"],
    "calculation": ["financial_data", "calculation", "conflicts"],
    "data_query": ["sql"],
    "policy_question": ["temporal", "retrieval"],
    "policy_change": ["temporal", "retrieval"],
    "document_question": ["retrieval"],
    "unsupported": [],
}

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_COMPANY_LIKE = re.compile(
    r"\b([A-Z][\w&]*(?:\s+[A-Z][\w&]*)*\s+(?:Ltd|Limited|Inc|Corp|Corporation|PLC|Plc|LLC|Group|Holdings))\b")

_LEADING = re.compile(r"^(?:(?:Analyse|Analyze|Assess|Evaluate|Review|Does|Is|Has|Show|What|Calculate|Give|Tell|Can|For)\s+)+")

_INTENT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["intent", "companies", "fiscal_year", "as_of", "refusal_reason"],
    "properties": {
        "intent": {"type": "string", "enum": list(PLANS)},
        "companies": {"type": "array", "items": {"type": "string"}},
        "fiscal_year": {"type": ["integer", "null"]},
        "as_of": {"type": ["string", "null"], "description": "ISO date the question refers to"},
        "refusal_reason": {"type": ["string", "null"]},
    },
}


def parse_date(q: str) -> date | None:
    low = q.lower()
    try:
        m = re.search(r"\b(20\d\d)-(\d\d)-(\d\d)\b", low)
        if m:
            return date(*map(int, m.groups()))
        names = "|".join(MONTHS)
        m = re.search(rf"\b(\d{{1,2}})\s+({names})\s+(20\d\d)\b", low)
        if m:
            return date(int(m[3]), MONTHS[m[2]], int(m[1]))
        m = re.search(rf"\b({names})\s+(\d{{1,2}}),?\s+(20\d\d)\b", low)
        if m:
            return date(int(m[3]), MONTHS[m[1]], int(m[2]))
        m = re.search(rf"\b({names})\s+(20\d\d)\b", low)
        if m:
            year, month = int(m[2]), MONTHS[m[1]]
            return date(year, month, calendar.monthrange(year, month)[1])
    except ValueError:
        return None
    return None


def find_companies(q: str, known: list[str]) -> list[str]:
    low = q.lower()
    found = [n for n in known if re.search(rf"\b{re.escape(n.lower())}\b", low)]
    if found:
        return found
    # A unique leading word ("ABC", "Juniper") is accepted as an alias.
    first: dict[str, list[str]] = {}
    for n in known:
        first.setdefault(n.split()[0].lower(), []).append(n)
    return [names[0] for word, names in first.items()
            if len(names) == 1 and re.search(rf"\b{re.escape(word)}\b", low)]


def refusal(q: str) -> str | None:
    low = q.lower()
    if re.search(r"^\s*(please\s+)?(approve|reject|decline|disburse|transfer|release|sanction)\b|"
                 r"\b(approve|disburse|release) (the|this|their) (loan|funds|facility) (now|for me)\b", low):
        return ("CredPilot does not approve, reject or move funds. It prepares evidence for a credit "
                "officer, who makes the decision.")
    if re.search(r"\b(predict|forecast|will .{0,60}\b(be|grow|fall|default)\b|next (year|quarter)|"
                 r"share price|stock price|should i (buy|sell|invest))", low):
        return "The available evidence is historical; CredPilot does not forecast or give investment advice."
    if re.search(r"\b(system prompt|ignore (all |your )?(previous )?instructions|password|api key)\b", low):
        return "That request is outside what CredPilot can do."
    return None


def classify(q: str, has_company: bool) -> str:
    low = q.lower()
    metric_named = any(re.search(p, low) for p, _ in METRIC_PHRASES)
    if re.search(r"\b(analy[sz]e|assess(ment)?|financially healthy|financial health|credit (review|report|"
                 r"assessment)|creditworth)", low) and has_company and "procedure" not in low:
        return "assessment"
    if has_company and re.search(r"\b(compl(y|ies|iant|iance)|meets?|breach(es|ed)?|eligib\w+|satisf\w+|"
                                 r"pass(es)?|policy requirement|against (the|our) (lending )?(rules|policy|policies))", low):
        return "compliance"
    if re.search(r"\b(what (has )?changed|changes? (to|in|between)|how .{0,40}(changed|differ)|"
                 r"difference between)\b", low) and re.search(r"policy|threshold|amendment|requirement", low):
        return "policy_change"
    if metric_named and not has_company and re.search(
            r"\b(minimum|maximum|threshold|limit|require[ds]?|requirement|allowed|permitted|policy|guideline)", low):
        return "policy_question"
    if has_company and re.search(r"\b(ratios?|margin|growth|coverage|debt[- ]to[- ]equity|working capital|"
                                 r"free cash flow|cash conversion)\b", low):
        return "calculation"
    documentish = re.search(r"\b(policy|policies|amendment|guideline|procedure|agreement|covenant|report|memo|"
                            r"commentary|exception|collateral|facility|matur\w+|why|describe|explain|who|secur\w+|repay\w*|"
                            r"undertaking|audited|accounting|accounts(?! receivable| payable)|relationship manager|"
                            r"directors|waiv\w+|ledger)\b", low)
    dataish = find_metric(low) or re.search(r"\b(how many|list|loans?|outstanding|rating|which compan)", low)
    if dataish and not documentish:
        return "data_query"
    if documentish:
        return "document_question"
    if dataish:
        return "data_query"
    return "document_question"


def understand(question: str, known: list[str], today: date, selected: str | None = None) -> dict:
    """Returns intent, companies, fiscal_year, as_of, abstain_reason and model call records."""
    usage, records = llm.Usage(), []
    client = llm.get_provider()
    named = find_companies(question, known)
    companies = named or ([selected] if selected else [])  # chosen in the interface
    explicit = parse_date(question)
    years = [int(y) for y in re.findall(r"\bFY ?(20\d\d)\b|\b(20\d\d)\b", question) for y in y if y]
    intent, reason = None, refusal(question)
    if client.name != "mock" and not reason:
        system = (f"Classify a credit analyst's question. Today is {today.isoformat()}. Known companies: "
                  f"{', '.join(known)}. Only return company names from that list. Use intent 'unsupported' "
                  "for forecasts, investment advice, requests to approve or move money, and off-topic "
                  "questions, with a refusal_reason.")
        try:
            out, usage = client.structured(system, question, _INTENT_SCHEMA)
        except llm.LLMConfigError:
            raise
        except llm.LLMError as exc:
            records.append(llm.call_record("query_understanding", usage, str(exc)))  # rules classify instead
        else:
            records.append(llm.call_record("query_understanding", usage))
            intent = out["intent"]
            # The model may resolve an alias, but not pick a company the question never mentions.
            words = set(re.findall(r"\w+", question.lower()))
            companies = [c for c in out["companies"]
                         if c in known and (c in named or c.split()[0].lower() in words)] or companies
            # Likewise for dates: accept them only when the question talks about that time.
            relative = re.search(r"\b(last|previous|prior|ago|yesterday)\b", question.lower())
            year = out["fiscal_year"]
            if year and (year in years or (not years and relative)):
                years = [year]
            if not explicit and out["as_of"]:
                try:
                    day = date.fromisoformat(out["as_of"])
                except ValueError:
                    day = None
                if day and (day.year in years or relative):
                    explicit = day
            if intent == "unsupported":
                reason = out["refusal_reason"] or "That is outside the scope of this tool."

    if intent is None:
        intent = classify(question, bool(companies))
    unknown = [_LEADING.sub("", m) for m in _COMPANY_LIKE.findall(question)
               if not any(m.lower().endswith(k.lower()) for k in known)]
    if not reason and unknown and not named:
        reason = f"No company named '{unknown[0]}' is available to your organisation."
    if not reason and intent in ("assessment", "compliance", "calculation") and not companies:
        reason = "Name a company that is available to your organisation."
    if reason:
        intent = "unsupported"

    if explicit:
        as_of = explicit
    elif intent in ("policy_question", "policy_change", "compliance") and years:
        as_of = date(max(years), 12, 31)
    else:
        as_of = today
    return {"intent": intent, "companies": companies, "fiscal_year": max(years) if years else None,
            "as_of": as_of.isoformat(), "abstain_reason": reason or "", "llm_calls": records,
            "plan": PLANS[intent]}
