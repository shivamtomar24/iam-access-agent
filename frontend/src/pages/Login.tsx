import { FormEvent, useState } from "react";
import { api } from "../api";

const DEMO_USERS = [
  { email: "emma.employee@acme.test", label: "Emma · Finance employee" },
  { email: "john.dev@acme.test", label: "John · Engineer" },
  { email: "maria.manager@acme.test", label: "Maria · Finance manager" },
  { email: "alice.admin@acme.test", label: "Alice · IAM admin" },
];
const DEMO_PASSWORD = "Password123!";

export function Login({ onLogin }: { onLogin: () => void }) {
  const [email, setEmail] = useState(DEMO_USERS[0].email);
  const [password, setPassword] = useState(DEMO_PASSWORD);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e?: FormEvent, override?: string) {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.login(override ?? email, override ? DEMO_PASSWORD : password);
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <form className="card login-card" onSubmit={submit}>
        <div className="brand brand-lg">
          <span className="brand-mark">◆</span> IAM Access Agent
        </div>
        <p className="muted">Request access to internal applications in plain language.</p>
        <label>
          Email
          <input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
        </label>
        <label>
          Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </label>
        {error && <div className="alert alert-error">{error}</div>}
        <button className="btn btn-primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>

        <div className="demo-users">
          <div className="muted small">Demo accounts (password {DEMO_PASSWORD})</div>
          {DEMO_USERS.map((u) => (
            <button type="button" key={u.email} className="btn btn-ghost" onClick={() => submit(undefined, u.email)}>
              {u.label}
            </button>
          ))}
        </div>
      </form>
    </div>
  );
}
