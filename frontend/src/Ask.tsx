import { FormEvent, ReactNode, useState } from "react";
import { api, session } from "./api";
import { Badge, button, buttonGhost, Card, Empty, ErrorBox, input, Table, useLoad } from "./ui";

const EXAMPLES = [
  "Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies?",
  "What changed in the lending policy thresholds?",
  "What was the maximum debt-to-equity ratio allowed on 2023-06-30?",
  "Which companies have a current ratio below 1.2 in 2025?",
  "When does the ABC Ltd loan facility mature?",
  "Will ABC Ltd revenue grow next year?",
];

export function Ask({ companies }: { companies: any[] }) {
  const [question, setQuestion] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [asOf, setAsOf] = useState("");
  const [review, setReview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<any>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setResult(await api("/api/query", {
        method: "POST",
        body: JSON.stringify({
          question, company_id: companyId ? Number(companyId) : null,
          as_of: asOf || null, human_review: review,
        }),
      }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <form onSubmit={submit} className="space-y-3">
          <textarea className={`${input} w-full`} rows={3} maxLength={2000} required minLength={3}
            aria-label="Question" placeholder="Ask about a company, a policy or a document…"
            value={question} onChange={(e) => setQuestion(e.target.value)} />
          <div className="flex flex-wrap items-center gap-3">
            <select className={input} value={companyId} onChange={(e) => setCompanyId(e.target.value)} aria-label="Company">
              <option value="">Company: from question</option>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <label className="text-sm text-slate-600">As of{" "}
              <input type="date" className={input} value={asOf} onChange={(e) => setAsOf(e.target.value)} />
            </label>
            <label className="flex items-center gap-1.5 text-sm text-slate-600">
              <input type="checkbox" checked={review} onChange={(e) => setReview(e.target.checked)} />
              Pause adverse results for review
            </label>
            <button className={`${button} ml-auto`} disabled={busy}>{busy ? "Working…" : "Ask"}</button>
          </div>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((x) => (
              <button type="button" key={x} onClick={() => setQuestion(x)} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 hover:bg-slate-200">
                {x.length > 60 ? `${x.slice(0, 57)}…` : x}
              </button>
            ))}
          </div>
        </form>
      </Card>
      {error && <ErrorBox message={error} />}
      {result ? <Result key={result.workflow_id} result={result} onChange={setResult} />
        : !busy && <Empty>Ask a question to see the answer and how it was reached.</Empty>}
    </div>
  );
}

function inline(text: string): ReactNode {
  return text.split(/(\*\*[^*]+\*\*)/).map((part, i) =>
    part.startsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part);
}

/** Renders the small Markdown subset the backend emits. All text is escaped by React. */
function Report({ text }: { text: string }) {
  return (
    <div className="space-y-1 text-sm leading-relaxed">
      {text.split("\n").map((line, i) => {
        if (line.startsWith("# ")) return <h2 key={i} className="text-lg font-semibold">{line.slice(2)}</h2>;
        if (line.startsWith("## ")) return <h3 key={i} className="pt-3 font-semibold text-slate-700">{line.slice(3)}</h3>;
        if (line.startsWith("- ")) return <p key={i} className="pl-4 -indent-3">• {inline(line.slice(2))}</p>;
        if (line.startsWith("_")) return <p key={i} className="pt-3 text-xs text-slate-500">{line.replaceAll("_", "")}</p>;
        return line ? <p key={i}>{inline(line)}</p> : null;
      })}
    </div>
  );
}

function LlmBadge({ llm }: { llm: any }) {
  const [label, tone] = ({
    rules: ["Rule-based (no model)", "bg-slate-100 text-slate-700"],
    live: [`Live model: ${llm.model}`, "bg-emerald-100 text-emerald-800"],
    degraded: [`Degraded: a model step failed`, "bg-amber-100 text-amber-900"],
    not_called: [`Model not needed`, "bg-slate-100 text-slate-700"],
  } as Record<string, [string, string]>)[llm.mode] ?? [llm.mode, "bg-slate-100 text-slate-700"];
  const detail = llm.failures?.map((f: any) => `${f.step}: ${f.error}`).join("; ")
    || `${llm.input_tokens} input / ${llm.output_tokens} output tokens`;
  return <span data-testid="llm-mode" title={detail} className={`rounded-full px-2 py-0.5 text-xs font-medium ${tone}`}>{label}</span>;
}

function Result({ result, onChange }: { result: any; onChange: (r: any) => void }) {
  const tabs = [
    ["Report", true],
    ["Agent activity", result.trace?.length],
    ["SQL", result.sql],
    ["Evidence & citations", result.citations?.length || result.evidence?.length],
    ["Ratios", result.calculations?.length],
    ["Policy", result.evaluation || result.resolved],
    ["Conflicts", result.conflicts?.length],
  ].filter(([, show]) => show).map(([name]) => name as string);
  const [tab, setTab] = useState("Report");

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Badge value={result.status} />
        <Badge value={result.intent} />
        {result.evidence_quality && <span className="text-xs text-slate-500">evidence <Badge value={result.evidence_quality.level} /></span>}
        {result.evaluation && <span className="text-xs text-slate-500">policy <Badge value={result.evaluation.overall} /></span>}
        {result.llm && <LlmBadge llm={result.llm} />}
        <span className="ml-auto text-xs text-slate-400">{result.latency_ms} ms · as of {result.as_of}</span>
      </div>
      <nav className="mb-4 flex flex-wrap gap-1 border-b border-slate-200">
        {tabs.map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-3 py-1.5 text-sm ${tab === t ? "border-indigo-600 font-medium text-indigo-700" : "border-transparent text-slate-500"}`}>
            {t}
          </button>
        ))}
      </nav>
      {tab === "Report" && (
        <>
          {result.status === "awaiting_review" && <ReviewPanel result={result} onDone={onChange} />}
          <Report text={result.answer ?? result.pending_review?.draft ?? ""} />
        </>
      )}
      {tab === "Agent activity" && (
        <Table columns={["step", "status", "ms", "detail"]} rows={result.trace.map((t: any) => [
          t.node.replaceAll("_", " "), <Badge value={t.status} />, t.duration_ms,
          <code className="text-xs break-all">{JSON.stringify(t.detail)}</code>,
        ])} />
      )}
      {tab === "SQL" && (
        <div className="space-y-3">
          {result.sql.sql && <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">{result.sql.sql}</pre>}
          <p className="text-xs text-slate-500">Status {result.sql.status}; generator {result.sql.generator ?? "—"}; executed with a read-only role.</p>
          {result.sql.status === "ok" ? <Table columns={result.sql.columns} rows={result.sql.rows} /> : <ErrorBox message={result.sql.reason} />}
        </div>
      )}
      {tab === "Evidence & citations" && <Evidence result={result} />}
      {tab === "Ratios" && (
        <Table columns={["metric", "year", "value", "formula", "inputs"]} rows={result.calculations.map((c: any) => [
          c.label, c.fiscal_year,
          c.status === "ok" ? `${Number(c.value).toFixed(2)}${c.unit === "percent" ? "%" : c.unit === "ratio" ? "x" : ""}` : <span className="text-amber-700">{c.reason}</span>,
          <span className="text-xs text-slate-500">{c.formula}</span>,
          <span className="text-xs">{c.inputs.map((i: any) => `${i.name} FY${i.fiscal_year}=${i.value ?? "missing"}`).join("; ")}</span>,
        ])} />
      )}
      {tab === "Policy" && <Policy result={result} />}
      {tab === "Conflicts" && (
        <ul className="space-y-2">
          {result.conflicts.map((c: any, i: number) => (
            <li key={i} className="flex gap-2 text-sm"><Badge value={c.severity} /><span><b>{c.type.replaceAll("_", " ")}.</b> {c.message}</span></li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Evidence({ result }: { result: any }) {
  return (
    <div className="space-y-4">
      <ul className="space-y-2">
        {result.citations.map((c: any) => (
          <li key={c.id} className="rounded border border-slate-200 p-2 text-sm">
            <b className="mr-2 text-indigo-700">{c.id}</b>
            {c.type === "document" && <><span className="text-slate-500">{c.title} {c.version}{c.page ? `, p.${c.page}` : ""}</span><blockquote className="mt-1 border-l-2 border-slate-300 pl-2">{c.quote}</blockquote><Passage id={c.chunk_id} /></>}
            {c.type === "calculation" && <span>{c.metric.replaceAll("_", " ")} FY{c.fiscal_year}: {c.formula}</span>}
            {c.type === "query" && <span>Database query returning {c.row_count} row(s)</span>}
            {c.type === "chunk" && <><span>Conflicting passage</span><Passage id={c.chunk_id} /></>}
          </li>
        ))}
      </ul>
      {result.excluded?.length > 0 && <ErrorBox message={`${result.excluded.length} retrieved passage(s) were excluded because they contain instructions aimed at an AI system.`} />}
      {result.rejected_claims?.length > 0 && <ErrorBox message={`Removed by verification: ${result.rejected_claims.map((c: any) => `${c.text} (${c.rejected_because})`).join(" | ")}`} />}
      <details>
        <summary className="cursor-pointer text-sm text-slate-600">All retrieved passages ({result.evidence?.length ?? 0})</summary>
        <ul className="mt-2 space-y-2">
          {result.evidence?.map((e: any) => (
            <li key={e.chunk_id} className="rounded bg-slate-50 p-2 text-xs"><b>{e.title} {e.version}</b> · score {e.score.toFixed(2)}<p>{e.text}</p></li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function Passage({ id }: { id: number }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-1">
      <button className="text-xs text-indigo-700 underline" onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"} source passage</button>
      {open && <PassageText id={id} />}
    </div>
  );
}

function PassageText({ id }: { id: number }) {
  const { data, error } = useLoad(() => api(`/api/chunks/${id}`), [id]);
  if (error) return <ErrorBox message={error} />;
  return <p className="mt-1 rounded bg-amber-50 p-2 text-xs">{data ? `${data.title} v${data.version.version}, page ${data.page}: ${data.text}` : "Loading…"}</p>;
}

function Policy({ result }: { result: any }) {
  const r = result.resolved;
  return (
    <div className="space-y-4">
      {result.evaluation && (
        <Table columns={["rule", "status", "actual", "requirement", "source"]} rows={result.evaluation.findings.map((f: any) => [
          f.label, <Badge value={f.status} />, f.actual_display, f.requirement,
          <span className="text-xs">{f.source.title} {f.source.version}{f.notes.length ? ` — ${f.notes.join("; ")}` : ""}</span>,
        ])} />
      )}
      {r && (
        <>
          <p className="text-sm">Versions applied on {r.as_of}: {r.applied_versions.map((v: any) => `${v.title} ${v.version}`).join(", ") || "none"}</p>
          <Table columns={["not applied", "version", "why"]} rows={r.not_applied.map((v: any) => [v.title, v.version, v.why])} />
        </>
      )}
    </div>
  );
}

function ReviewPanel({ result, onDone }: { result: any; onDone: (r: any) => void }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (session.role === "viewer") return <ErrorBox message="An analyst must review this result before it is final." />;
  async function decide(action: string) {
    setBusy(true);
    try {
      onDone(await api(`/api/workflows/${result.workflow_id}/review`, { method: "POST", body: JSON.stringify({ action, note }) }));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <div className="mb-4 space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3">
      <p className="text-sm font-medium">Human review required: {result.pending_review?.overall_status?.replaceAll("_", " ")}</p>
      <input className={`${input} w-full`} placeholder="Reviewer note" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex gap-2">
        {["accept", "escalate", "reject"].map((a) => <button key={a} disabled={busy} className={buttonGhost} onClick={() => decide(a)}>{a}</button>)}
      </div>
      {error && <ErrorBox message={error} />}
    </div>
  );
}
