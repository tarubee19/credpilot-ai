import { FormEvent, StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, session } from "./api";
import { Account, Users } from "./Users";
import { Ask } from "./Ask";
import { button, Card, ErrorBox, input, useLoad } from "./ui";
import { Companies, Documents, Evaluation, History, PolicyTimeline } from "./views";
import "./index.css";

function Login({ onDone }: { onDone: () => void }) {
  const [email, setEmail] = useState("analyst@demo.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      session.save(r.access_token, r.role);
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <main className="mx-auto mt-24 max-w-sm px-4">
      <Card>
        <h1 className="mb-1 text-xl font-semibold">CredPilot AI</h1>
        <p className="mb-4 text-sm text-slate-500">Evidence-backed credit decision support</p>
        <form onSubmit={submit} className="space-y-3">
          <input className={`${input} w-full`} type="text" aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <input className={`${input} w-full`} type="password" aria-label="Password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          {error && <ErrorBox message={error} />}
          <button className={`${button} w-full`} disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </Card>
    </main>
  );
}

const PAGES = ["Ask", "Companies", "Documents", "Policy", "History", "Evaluation", "Users", "Account"] as const;

/** Ends the session on the server too; the local token is dropped even if that call fails. */
async function signOut() {
  await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
  session.clear();
  location.reload();
}

/** What the server is configured to do, and whether the provider accepts the key. */
function LlmStatus() {
  const { data } = useLoad<any>(() => api("/api/llm/status"), []);
  if (!data) return null;
  const [label, tone] = data.mode === "rules" ? ["Rule-based mode", "bg-slate-100 text-slate-700"]
    : data.available ? [`Live: ${data.model}`, "bg-emerald-100 text-emerald-800"]
    : [`Model unavailable: ${data.model}`, "bg-red-100 text-red-800"];
  return <span data-testid="llm-status" title={data.detail ?? data.provider} className={`rounded-full px-2 py-0.5 text-xs font-medium ${tone}`}>{label}</span>;
}

function Shell() {
  const [page, setPage] = useState<(typeof PAGES)[number]>("Ask");
  const companies = useLoad<any[]>(() => api("/api/companies"), []);
  const list = companies.data ?? [];
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-2">
          <strong>CredPilot AI</strong>
          <nav className="flex flex-wrap gap-1">
            {PAGES.filter((p) => p !== "Users" || session.role === "admin").map((p) => (
              <button key={p} onClick={() => setPage(p)} aria-current={page === p ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 text-sm ${page === p ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}>{p}</button>
            ))}
          </nav>
          <span className="ml-auto"><LlmStatus /></span>
          <span className="text-xs text-slate-500">{session.role}</span>
          <button className="text-sm text-slate-500 underline" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        {companies.error && <ErrorBox message={companies.error} />}
        {/* Ask stays mounted so an answer survives switching tabs. */}
        <div hidden={page !== "Ask"}><Ask companies={list} /></div>
        {page === "Companies" && !companies.loading && <Companies companies={list} />}
        {page === "Documents" && <Documents companies={list} />}
        {page === "Policy" && <PolicyTimeline />}
        {page === "History" && <History />}
        {page === "Evaluation" && <Evaluation />}
        {page === "Users" && <Users />}
        {page === "Account" && <Account />}
      </main>
      <footer className="pb-6 text-center text-xs text-slate-400">Decision support only. CredPilot does not approve loans or move money. Demo data is fictional.</footer>
    </div>
  );
}

function App() {
  const [signedIn, setSignedIn] = useState(!!session.token);
  return signedIn ? <Shell /> : <Login onDone={() => setSignedIn(true)} />;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
