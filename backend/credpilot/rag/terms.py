"""Lending vocabulary: words a question may use for what a document says differently."""
import re

_GROUPS = [
    ("mature", "matures", "maturity", "repay", "repayment"),
    ("secured", "secure", "security", "collateral"),
    ("waive", "waiver", "waiving"),
    ("authorise", "authorize", "sign", "signature", "approval"),
    ("directors", "management", "commentary"),
    ("differ", "differs", "disagrees", "disagreement", "conflicting"),
    ("gap", "missing"),
    ("accounting", "accounts", "audited"),
    ("substitute", "cure"),
    ("rate", "annum"),
]


def expand(query: str) -> str:
    """The query plus the other members of any group it touches."""
    words = set(re.findall(r"[a-z]+", query.lower()))
    extra = [w for group in _GROUPS if words & set(group) for w in group if w not in words]
    return f"{query} {' '.join(extra)}" if extra else query


def variants(word: str) -> set[str]:
    """Forms that count as a match for `word`, as the tokeniser writes them (plural -s removed)."""
    singular = lambda w: w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
    out = {word}
    for group in _GROUPS:
        forms = {singular(w) for w in group}
        if word in forms:
            out |= forms
    return out
