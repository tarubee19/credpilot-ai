import { ReactNode, useCallback, useEffect, useState } from "react";

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    load().then(
      (data) => live && setState({ data, loading: false }),
      (e: Error) => live && setState({ error: e.message, loading: false }),
    );
    return () => {
      live = false;
    };
  }, [...deps, tick]);
  return { ...state, reload: useCallback(() => setTick((t) => t + 1), []) };
}

export const Card = ({ title, children, actions }: { title?: string; children: ReactNode; actions?: ReactNode }) => (
  <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
    {(title || actions) && (
      <header className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
        {actions}
      </header>
    )}
    {children}
  </section>
);

export const Loading = () => <p className="animate-pulse p-4 text-sm text-slate-500">Loading…</p>;
export const Empty = ({ children }: { children: ReactNode }) => (
  <p className="p-4 text-center text-sm text-slate-500">{children}</p>
);
export const ErrorBox = ({ message }: { message: string }) => (
  <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{message}</div>
);
export const Success = ({ children }: { children: ReactNode }) => (
  <div role="status" className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{children}</div>
);

const TONES: Record<string, string> = {
  compliant: "bg-emerald-100 text-emerald-800",
  approved: "bg-emerald-100 text-emerald-800",
  answered: "bg-emerald-100 text-emerald-800",
  ok: "bg-emerald-100 text-emerald-800",
  sufficient: "bg-emerald-100 text-emerald-800",
  non_compliant: "bg-red-100 text-red-800",
  rejected: "bg-red-100 text-red-800",
  error: "bg-red-100 text-red-800",
  high: "bg-red-100 text-red-800",
  requires_review: "bg-amber-100 text-amber-800",
  awaiting_review: "bg-amber-100 text-amber-800",
  partial: "bg-amber-100 text-amber-800",
  medium: "bg-amber-100 text-amber-800",
};

export const Badge = ({ value }: { value: string }) => (
  <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONES[value] ?? "bg-slate-100 text-slate-700"}`}>
    {value.replaceAll("_", " ")}
  </span>
);

export function Table({ columns, rows }: { columns: string[]; rows: ReactNode[][] }) {
  if (!rows.length) return <Empty>No rows.</Empty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-xs text-slate-500 uppercase">
          <tr>{columns.map((c) => <th key={c} className="px-2 py-1.5 font-medium">{c.replaceAll("_", " ")}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j} className="px-2 py-1.5 align-top tabular-nums">{v ?? "—"}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const button = "rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50";
export const buttonGhost = "rounded-md border border-slate-300 px-2.5 py-1 text-sm hover:bg-slate-50 disabled:opacity-50";
export const input = "rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm";
