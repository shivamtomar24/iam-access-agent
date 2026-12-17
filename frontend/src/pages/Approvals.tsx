import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../components/StatusBadge";
import type { AccessRequest, Application } from "../types";

export function Approvals({ onChange }: { onChange?: () => void }) {
  const [pending, setPending] = useState<AccessRequest[]>([]);
  const [apps, setApps] = useState<Record<string, Application>>({});
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(() => {
    Promise.all([api.pendingApprovals(), api.applications()])
      .then(([p, a]) => {
        setPending(p);
        setApps(Object.fromEntries(a.map((x) => [x.slug, x])));
        setLoaded(true);
      })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  return (
    <div className="stack">
      {error && <div className="alert alert-error">{error}</div>}
      <h2 className="page-title">Pending approvals <span className="count">{pending.length}</span></h2>
      {loaded && pending.length === 0 && <div className="card muted">Nothing waiting for your decision. 🎉</div>}
      {pending.map((r) => (
        <ApprovalCard key={r.id} req={r} app={apps[r.application.slug]} onDone={() => { load(); onChange?.(); }} />
      ))}
    </div>
  );
}

function ApprovalCard({ req, app, onDone }: { req: AccessRequest; app?: Application; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const [role, setRole] = useState(req.recommended_role);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const maxLevel = app?.roles.find((x) => x.name === req.recommended_role)?.privilege_level ?? 99;

  async function decide(kind: "approve" | "reject") {
    setBusy(true);
    setError("");
    try {
      if (kind === "approve") await api.approve(req.id, comment, role);
      else await api.reject(req.id, comment);
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="card approval">
      <div className="approval-head">
        <div>
          <div className="title">{req.requester.full_name} → {req.application.name}</div>
          <div className="muted small">{req.requester.email} · {req.requester.department} · #{req.id} · {formatDate(req.created_at)}</div>
        </div>
        {app && <span className={`sens sens-${app.sensitivity}`}>{app.sensitivity} sensitivity</span>}
      </div>

      <div className="grid2">
        <div>
          <div className="label">Request</div>
          <blockquote>{req.original_text || req.justification || "No justification provided."}</blockquote>
          {req.ai_explanation && (<><div className="label">AI recommendation</div><p>{req.ai_explanation}</p></>)}
        </div>
        <div>
          <div className="kv">
            <span>Requested</span><b>{req.requested_role ?? "not specified"}</b>
            <span>Recommended</span><b>{req.recommended_role}</b>
            <span>Source</span><b>{req.created_via === "agent" ? "AI assistant" : "Form"}</b>
          </div>
          <div className="label">Policy checks</div>
          <ul className="reasons">{req.policy_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      </div>

      <div className="decision-bar">
        <label className="inline">
          Grant role
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            {(app?.roles ?? []).filter((x) => x.privilege_level <= maxLevel).map((x) => (
              <option key={x.name} value={x.name}>{x.name}</option>
            ))}
          </select>
        </label>
        <input placeholder="Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
        <button className="btn btn-danger" disabled={busy} onClick={() => decide("reject")}>Reject</button>
        <button className="btn btn-success" disabled={busy} onClick={() => decide("approve")}>Approve & provision</button>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
    </div>
  );
}
