import { FormEvent, useState } from "react";
import { api, download, session } from "./api";
import { Badge, button, buttonGhost, Card, Empty, ErrorBox, input, Loading, Success, Table, useLoad } from "./ui";

function Trend({ label, points }: { label: string; points: [number, number | null][] }) {
  const values = points.map((p) => p[1]).filter((v): v is number => v !== null);
  if (!values.length) return null;
  const min = Math.min(0, ...values), max = Math.max(0, ...values), span = max - min || 1;
  const zero = 70 - ((0 - min) / span) * 60;
  return (
    <figure className="min-w-48 flex-1">
      <figcaption className="text-xs text-slate-500">{label} (millions)</figcaption>
      <svg viewBox="0 0 200 90" role="img" aria-label={`${label} by fiscal year`} className="w-full">
        {points.map(([year, v], i) => {
          const x = 8 + i * (190 / points.length), w = 190 / points.length - 8;
          const y = v === null ? zero : 70 - ((v - min) / span) * 60;
          return (
            <g key={year}>
              {v !== null && <rect x={x} width={w} y={Math.min(y, zero)} height={Math.max(1, Math.abs(zero - y))} className={v < 0 ? "fill-red-500" : "fill-indigo-500"}><title>{`FY${year}: ${v}`}</title></rect>}
              <text x={x + w / 2} y={85} textAnchor="middle" className="fill-slate-500 text-[8px]">{year}</text>
            </g>
          );
        })}
        <line x1="0" x2="200" y1={zero} y2={zero} className="stroke-slate-300" />
      </svg>
    </figure>
  );
}

export function Companies({ companies }: { companies: any[] }) {
  const [id, setId] = useState<number | undefined>(companies[0]?.id);
  const { data, error, loading } = useLoad(() => (id ? api(`/api/companies/${id}/financials`) : Promise.resolve(null)), [id]);
  if (!companies.length) return <Empty>No companies. Run the seed command.</Empty>;
  const current = data?.statements.filter((s: any) => s.is_current) ?? [];
  const metrics = current.length ? data.ratios[current.at(-1).fiscal_year].map((r: any) => r.metric) : [];
  const lines = ["revenue", "gross_profit", "operating_income", "net_income", "current_assets", "current_liabilities", "total_debt", "total_equity", "operating_cash_flow"];
  return (
    <div className="space-y-4">
      <select className={input} value={id} onChange={(e) => setId(Number(e.target.value))} aria-label="Company">
        {companies.map((c) => <option key={c.id} value={c.id}>{c.name}{c.is_synthetic ? "" : " (SEC)"}</option>)}
      </select>
      {error && <ErrorBox message={error} />}
      {loading && <Loading />}
      {data && !loading && (
        <>
          <Card title={`${data.company.name} · ${data.company.industry}`}>
            <p className="mb-3 text-sm text-slate-600">{data.company.description}</p>
            <div className="flex flex-wrap gap-4">
              {["revenue", "net_income", "operating_cash_flow", "total_debt"].map((k) => (
                <Trend key={k} label={k.replaceAll("_", " ")} points={current.map((s: any) => [s.fiscal_year, s[k] === null ? null : Number(s[k])])} />
              ))}
            </div>
          </Card>
          <Card title="Statements (current versions, millions)">
            <Table columns={["line item", ...current.map((s: any) => `FY${s.fiscal_year}${s.is_restatement ? " (restated)" : ""}`)]}
              rows={lines.map((k) => [k.replaceAll("_", " "), ...current.map((s: any) => (s[k] === null ? null : Number(s[k]).toLocaleString()))])} />
            <p className="mt-2 text-xs text-slate-500">Source: {current.at(-1)?.source_ref}</p>
          </Card>
          <Card title="Financial ratios">
            <Table columns={["metric", ...current.map((s: any) => `FY${s.fiscal_year}`)]}
              rows={metrics.map((m: string, i: number) => [
                data.ratios[current[0].fiscal_year][i].label,
                ...current.map((s: any) => {
                  const r = data.ratios[s.fiscal_year][i];
                  return r.status === "ok" ? Number(r.value).toFixed(2) : <span title={r.reason}>n/a</span>;
                }),
              ])} />
          </Card>
          <Card title="Loans and past reviews">
            <Table columns={["type", "principal", "outstanding", "rate %", "matures", "status"]}
              rows={data.loans.map((l: any) => [l.loan_type, l.principal, l.outstanding, l.interest_rate, l.maturity_date, l.status])} />
            <Table columns={["date", "rating", "outcome", "note"]} rows={data.assessments.map((a: any) => [a.assessment_date, a.rating, a.outcome, a.note])} />
          </Card>
        </>
      )}
    </div>
  );
}

export function Documents({ companies }: { companies: any[] }) {
  const { data, error, loading, reload } = useLoad<any[]>(() => api("/api/documents"), []);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<number>();
  const role = session.role;

  async function act(work: () => Promise<string>) {
    setBusy(true);
    setMessage("");
    setFailure("");
    try {
      setMessage(await work());
      reload();
    } catch (e) {
      setFailure((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = new FormData(form);
    for (const [k, v] of Array.from(body.entries())) if (v === "") body.delete(k);
    act(async () => {
      const r = await api("/api/documents", { method: "POST", body });
      form.reset();
      return r.created ? "Uploaded and indexed as a draft. It has no effect until approved." : "This exact content was already uploaded.";
    });
  }

  return (
    <div className="space-y-4">
      {role !== "viewer" && (
        <Card title="Upload a document (PDF, XLSX, CSV, TXT)">
          <form onSubmit={upload} className="flex flex-wrap items-end gap-3 text-sm">
            <input name="file" type="file" required accept=".pdf,.xlsx,.csv,.txt,.md" />
            <input name="title" className={input} placeholder="Title" required minLength={3} />
            <select name="doc_type" className={input} aria-label="Document type">
              <option value="">Detect type</option>
              {["lending_policy", "policy_amendment", "risk_guideline", "procedure", "annual_report", "financial_statement", "loan_agreement", "memo", "other"].map((t) => <option key={t} value={t}>{t.replaceAll("_", " ")}</option>)}
            </select>
            <input name="version_label" className={`${input} w-24`} placeholder="Version" />
            <select name="company_id" className={input} aria-label="Company">
              <option value="">Organisation-wide</option>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <label>Effective from <input name="effective_from" type="date" className={input} /></label>
            <button className={button} disabled={busy}>{busy ? "Processing…" : "Upload"}</button>
          </form>
        </Card>
      )}
      {message && <Success>{message}</Success>}
      {failure && <ErrorBox message={failure} />}
      {error && <ErrorBox message={error} />}
      {loading && !data && <Loading />}
      {data?.length === 0 && <Empty>No documents yet.</Empty>}
      {data && data.length > 0 && (
        <Card title="Documents and versions">
          <Table columns={["document", "type", "version", "status", "effective", "approved", "uploaded", ""]}
            rows={data.flatMap((d) => d.versions.map((v: any) => [
              <span>{d.title}{v.warnings.length > 0 && <span className="block text-xs text-amber-700">⚠ {v.warnings.join("; ")}</span>}</span>,
              d.doc_type.replaceAll("_", " "), v.version, <Badge value={v.status} />,
              `${v.effective_from ?? "?"} → ${v.effective_to ?? "open"}`, v.approval_date, v.upload_date.slice(0, 10),
              <span className="flex gap-1">
                <button className={buttonGhost} onClick={() => setOpen(v.id)}>View</button>
                <button className={buttonGhost} onClick={() => act(async () => {
                  await download(`/api/document-versions/${v.id}/file`, v.filename);
                  return `Downloaded ${v.filename}.`;
                })}>Original</button>
                {role === "admin" && !["lending_policy", "policy_amendment", "risk_guideline"].includes(d.doc_type) && (
                  <button className={buttonGhost} disabled={busy} onClick={() => act(async () => {
                    await api(`/api/documents/${d.id}/access`, { method: "PUT", body: JSON.stringify({ restricted: !d.restricted }) });
                    return d.restricted ? `${d.title} is visible to the organisation.` : `${d.title} is now limited to administrators and listed users.`;
                  })}>{d.restricted ? "Unrestrict" : "Restrict"}</button>
                )}
                {role === "admin" && v.status !== "approved" && (
                  <button className={buttonGhost} disabled={busy} onClick={() => act(async () => {
                    await api(`/api/document-versions/${v.id}`, { method: "PATCH", body: JSON.stringify({ status: "approved" }) });
                    return `Approved ${d.title} ${v.version}.`;
                  })}>Approve</button>
                )}
              </span>,
            ]))} />
        </Card>
      )}
      {open && <Version id={open} onClose={() => setOpen(undefined)} />}
    </div>
  );
}

function Version({ id, onClose }: { id: number; onClose: () => void }) {
  const { data, error } = useLoad(() => api(`/api/document-versions/${id}/chunks`), [id]);
  return (
    <div className="fixed inset-0 z-10 flex justify-end bg-slate-900/40" onClick={onClose}>
      <aside className="h-full w-full max-w-xl overflow-y-auto bg-white p-5" onClick={(e) => e.stopPropagation()}>
        <button className={`${buttonGhost} mb-3`} onClick={onClose}>Close</button>
        {error && <ErrorBox message={error} />}
        {!data && !error && <Loading />}
        {data && (
          <>
            <p className="mb-2 text-xs break-all text-slate-500">{data.version.filename} · sha256 {data.version.content_hash} · source: {data.version.source}</p>
            {data.version.pages.some((p: any) => p.method !== "text") && (
              <p className="mb-2 text-xs text-amber-700">
                Read from page images: {data.version.pages.filter((p: any) => p.method !== "text").map((p: any) => `p.${p.page} ${p.method === "ocr" ? `OCR confidence ${p.confidence.toFixed(2)}` : "not read"}`).join(", ")}. Check against the original.
              </p>
            )}
            {data.figures.length > 0 && <Table columns={["table figure", "year", "value", "page", "read by"]} rows={data.figures.map((f: any) => [f.line_item.replaceAll("_", " "), f.fiscal_year, f.value, f.page, f.method])} />}
            {data.rules.length > 0 && <Table columns={["metric", "rule", "severity"]} rows={data.rules.map((r: any) => [r.metric.replaceAll("_", " "), `${r.operator} ${r.threshold}`, r.severity])} />}
            {data.chunks.map((c: any) => (
              <p key={c.id} className={`mt-2 rounded p-2 text-sm ${c.suspicious ? "bg-red-50" : "bg-slate-50"}`}>
                <b className="block text-xs text-slate-500">p.{c.page} {c.section}{c.suspicious ? " · flagged, excluded from answers" : ""}</b>{c.text}
              </p>
            ))}
          </>
        )}
      </aside>
    </div>
  );
}

export function PolicyTimeline() {
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const { data, error, loading } = useLoad(() => api(`/api/policy?as_of=${day}`), [day]);
  return (
    <div className="space-y-4">
      <label className="text-sm">Policy in force on <input type="date" className={input} value={day} onChange={(e) => e.target.value && setDay(e.target.value)} /></label>
      {error && <ErrorBox message={error} />}
      {loading && <Loading />}
      {data && !loading && (
        <>
          <Card title="Effective thresholds">
            <Table columns={["metric", "requirement", "severity", "source", "quote"]} rows={data.rules.map((r: any) => [r.metric.replaceAll("_", " "), `${r.operator} ${r.threshold}`, r.severity, `${r.title} ${r.version}`, <span className="text-xs">{r.quote}</span>])} />
          </Card>
          {data.overridden.length > 0 && <Card title="Superseded by amendment"><Table columns={["metric", "was", "from", "overridden by"]} rows={data.overridden.map((r: any) => [r.metric, r.threshold, r.version, r.overridden_by])} /></Card>}
          <Card title="Versions not applied on this date"><Table columns={["document", "version", "why", "effective", "uploaded"]} rows={data.not_applied.map((v: any) => [v.title, v.version, v.why, v.effective_from, v.upload_date.slice(0, 10)])} /></Card>
          <Card title="Latest is not the same as applicable">
            <Table columns={["", "version"]} rows={(["latest_uploaded", "latest_published", "latest_approved"] as const).map((k) => [k.replaceAll("_", " "), data[k] ? `${data[k].title} ${data[k].version}` : null])} />
          </Card>
        </>
      )}
    </div>
  );
}

export function History() {
  const { data, error, loading } = useLoad<any[]>(() => api("/api/workflows"), []);
  if (error) return <ErrorBox message={error} />;
  if (loading) return <Loading />;
  if (!data?.length) return <Empty>No questions asked yet.</Empty>;
  return <Card title="Recent workflows"><Table columns={["when", "question", "status", "ms"]} rows={data.map((w) => [new Date(w.created_at).toLocaleString(), w.question, <Badge value={w.status} />, w.latency_ms])} /></Card>;
}

export function Evaluation() {
  const { data, error, loading } = useLoad<any>(() => api("/api/evaluation"), []);
  if (error) return <ErrorBox message={error} />;
  if (loading) return <Loading />;
  if (!data?.available) return <Empty>No results. Run python evaluation/run_eval.py.</Empty>;
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Commit {data.commit} · {data.generated_at} · LLM {data.providers.llm} · embeddings {data.providers.embedding} · reranker {data.providers.reranker} ·
        SQL attacks blocked {data.sql_safety.blocked}/{data.sql_safety.n}
      </p>
      {data.providers.llm === "mock" && <ErrorBox message="Measured with the offline deterministic parser, not a language model. The benchmark and the parser share an author, so same-wording (dev) scores are regression checks, not evidence of generalisation." />}
      {data.heldout_first_run && (
        <ErrorBox message={`The held-out split below was rerun after fixing two bugs it revealed, so it is no longer unseen. First unseen run: ${Object.entries<string>(data.heldout_first_run).map(([k, v]) => `${k} ${v}`).join(", ")}.`} />
      )}
      {Object.entries<any>(data.splits).map(([split, categories]) => (
        <Card key={split} title={`${split} split`}>
          <Table columns={["category", "passed", "metrics", "p95 ms"]} rows={Object.entries<any>(categories).map(([name, s]) => [
            name, `${s.passed}/${s.n}`,
            <span className="text-xs">{Object.entries<any>(s.metrics).map(([k, v]) => `${k.replaceAll("_", " ")} ${v.value}`).join(" · ")}</span>,
            s.latency_ms.p95,
          ])} />
        </Card>
      ))}
    </div>
  );
}
