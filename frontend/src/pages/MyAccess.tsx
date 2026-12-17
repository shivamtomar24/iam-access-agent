import { useEffect, useState } from "react";
import { api } from "../api";
import { StatusBadge, formatDate } from "../components/StatusBadge";
import type { AccessGrant, AccessRequest } from "../types";

export function MyAccess() {
  const [requests, setRequests] = useState<AccessRequest[]>([]);
  const [grants, setGrants] = useState<AccessGrant[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.myRequests(), api.myGrants()])
      .then(([r, g]) => { setRequests(r); setGrants(g); })
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="stack">
      {error && <div className="alert alert-error">{error}</div>}
      <section className="card">
        <h2>Active access</h2>
        {grants.length === 0 ? <p className="muted">You have no provisioned access yet.</p> : (
          <table>
            <thead><tr><th>Application</th><th>Role</th><th>Account</th><th>Granted</th></tr></thead>
            <tbody>
              {grants.map((g) => (
                <tr key={g.id}>
                  <td>{g.application.name}</td><td><b>{g.role_name}</b></td>
                  <td><code>{g.external_account_id}</code></td><td>{formatDate(g.granted_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2>My requests</h2>
        {requests.length === 0 ? <p className="muted">No requests yet. Ask the assistant for access.</p> : (
          <table>
            <thead><tr><th>#</th><th>Application</th><th>Role</th><th>Status</th><th>Approver</th><th>Created</th></tr></thead>
            <tbody>
              {requests.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.application.name}{r.created_via === "agent" && <span className="tag">AI</span>}</td>
                  <td><b>{r.granted_role ?? r.recommended_role}</b></td>
                  <td><StatusBadge status={r.status} /></td>
                  <td>{r.approver?.full_name ?? "–"}{r.decision_comment && <div className="muted small">“{r.decision_comment}”</div>}</td>
                  <td>{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
