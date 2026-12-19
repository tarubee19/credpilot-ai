import { FormEvent, useState } from "react";
import { api, session } from "./api";
import { Badge, button, buttonGhost, Card, ErrorBox, input, Loading, Success, Table, useLoad } from "./ui";

const ROLES = ["viewer", "analyst", "admin"];

export function Users() {
  const { data, error, loading, reload } = useLoad<any[]>(() => api("/api/users"), []);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");

  async function act(work: () => Promise<string>) {
    setMessage("");
    setFailure("");
    try {
      setMessage(await work());
      reload();
    } catch (e) {
      setFailure((e as Error).message);
    }
  }

  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    act(async () => {
      await api("/api/users", { method: "POST", body: JSON.stringify(body) });
      form.reset();
      return `Created ${body.email}.`;
    });
  }

  const change = (id: number, body: object, done: string) =>
    act(async () => {
      await api(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
      return done;
    });

  return (
    <div className="space-y-4">
      <Card title="Add a user to your organisation">
        <form onSubmit={create} className="flex flex-wrap items-end gap-3 text-sm">
          <input name="email" type="email" className={input} placeholder="Email" aria-label="New user email" required />
          <input name="password" type="password" className={input} placeholder="Initial password (12+)" aria-label="Initial password" minLength={12} required autoComplete="new-password" />
          <select name="role" className={input} aria-label="Role">{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
          <button className={button}>Create</button>
        </form>
      </Card>
      {message && <Success>{message}</Success>}
      {failure && <ErrorBox message={failure} />}
      {error && <ErrorBox message={error} />}
      {loading && !data && <Loading />}
      {data && (
        <Card title="Users">
          <Table columns={["email", "role", "state", ""]} rows={data.map((u) => [
            u.email,
            <select className={input} value={u.role} aria-label={`Role of ${u.email}`} onChange={(e) => change(u.id, { role: e.target.value }, `${u.email} is now ${e.target.value}.`)}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select>,
            <Badge value={!u.active ? "disabled" : u.locked ? "locked" : "active"} />,
            <button className={buttonGhost} onClick={() => change(u.id, { active: !u.active }, `${u.email} ${u.active ? "disabled" : "enabled"}.`)}>{u.active ? "Disable" : "Enable"}</button>,
          ])} />
        </Card>
      )}
    </div>
  );
}

export function Account() {
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    setMessage("");
    setFailure("");
    try {
      const r = await api("/api/auth/password", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
      session.save(r.access_token, session.role);
      form.reset();
      setMessage("Password changed. Other sessions have been signed out.");
    } catch (e) {
      setFailure((e as Error).message);
    }
  }

  return (
    <Card title="Change password">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3 text-sm">
        <input name="current_password" type="password" className={input} placeholder="Current password" aria-label="Current password" required autoComplete="current-password" />
        <input name="new_password" type="password" className={input} placeholder="New password (12+)" aria-label="New password" minLength={12} required autoComplete="new-password" />
        <button className={button}>Change</button>
      </form>
      {message && <Success>{message}</Success>}
      {failure && <ErrorBox message={failure} />}
    </Card>
  );
}
