"""Run and resume workflows, and persist what happened."""
import time
import uuid
from datetime import date

from langgraph.types import Command

from .. import db as database
from ..documents.access import hidden_document_ids
from ..models import AgentTask, User, Workflow
from ..security import audit
from .graph import get_graph

_PUBLIC = ("intent", "plan", "company", "fiscal_year", "as_of", "answer", "claims", "citations",
           "rejected_claims", "verification", "evidence_quality", "calculations", "evaluation",
           "conflicts", "sql", "evidence", "excluded", "resolved", "trace", "errors", "review", "llm")


def _persist(workflow_id: str, org_id: int, user_id: int, question: str, state: dict, started: float,
             interrupts) -> dict:
    result = {k: state.get(k) for k in _PUBLIC}
    status = state.get("status", "failed")
    if interrupts:
        status = "awaiting_review"
        result["pending_review"] = interrupts[0].value
    usage = state.get("llm_calls") or []
    with database.session() as db:
        row = db.get(Workflow, workflow_id)
        if row is None:
            row = Workflow(id=workflow_id, org_id=org_id, user_id=user_id, question=question,
                           status=status, latency_ms=0)
            db.add(row)
        row.status, row.result = status, result
        row.latency_ms += int((time.perf_counter() - started) * 1000)
        row.input_tokens = sum(u["input_tokens"] for u in usage)
        row.output_tokens = sum(u["output_tokens"] for u in usage)
        db.flush()
        db.query(AgentTask).filter(AgentTask.workflow_id == workflow_id).delete()
        for seq, t in enumerate(state.get("trace") or []):
            db.add(AgentTask(workflow_id=workflow_id, seq=seq, node=t["node"], status=t["status"],
                             duration_ms=t["duration_ms"], detail=t["detail"]))
        audit(db, org_id, user_id, "workflow." + status, workflow_id=workflow_id,
              company=(state.get("company") or {}).get("name"))
        db.commit()
        return {"workflow_id": workflow_id, "question": question, "status": status,
                "latency_ms": row.latency_ms, **result}


def run(org_id: int, user_id: int, question: str, *, company_id: int | None = None,
        as_of: date | None = None, human_review: bool = False, today: date | None = None) -> dict:
    started = time.perf_counter()
    workflow_id = str(uuid.uuid4())
    with database.session() as db:
        user = db.get(User, user_id)
        if user is None or user.org_id != org_id:
            raise ValueError("user does not belong to this organisation")
        hidden = sorted(hidden_document_ids(db, user))
    out = get_graph().invoke(
        {"question": question, "org_id": org_id, "hidden_documents": hidden,
         "today": (today or date.today()).isoformat(),
         "requested_company_id": company_id, "requested_as_of": as_of.isoformat() if as_of else None,
         "human_review": human_review},
        {"configurable": {"thread_id": workflow_id}})
    interrupts = out.pop("__interrupt__", None)
    return _persist(workflow_id, org_id, user_id, question, out, started, interrupts)


def resume(workflow: Workflow, user_id: int, action: str, note: str) -> dict:
    started = time.perf_counter()
    config = {"configurable": {"thread_id": workflow.id}}
    out = get_graph().invoke(Command(resume={"action": action, "note": note, "reviewer_id": user_id}), config)
    interrupts = out.pop("__interrupt__", None)
    return _persist(workflow.id, workflow.org_id, workflow.user_id, workflow.question, out, started,
                    interrupts)
