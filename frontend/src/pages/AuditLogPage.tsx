import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../components/StatusBadge";
import type { AuditLog } from "../types";

const FILTERS = [
  { value: "", label: "All events" },
  { value: "access_request", label: "Access requests" },
  { value: "access.", label: "Provisioning" },
  { value: "agent", label: "AI agent" },
  { value: "auth", label: "Authentication" },
  { value: "policy", label: "Policy changes" },
];

export function AuditLogPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.auditLogs(filter).then(setLogs).catch((e) => setError(e.message));
  }, [filter]);

  return (
    <div className="stack">
      <div className="toolbar">
        <h2 className="page-title">Audit log</h2>
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
        </select>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <div className="card flush">
        <table>
          <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Entity</th><th>Details</th></tr></thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td className="nowrap">{formatDate(l.created_at)}</td>
                <td>{l.actor_email}</td>
                <td><span className={`action action-${l.action.split(".")[0]}`}>{l.action}</span></td>
                <td className="nowrap">{l.entity_type}{l.entity_id ? ` #${l.entity_id}` : ""}</td>
                <td>
                  <div className="details">
                    {Object.entries(l.details)
                      .filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && v.length === 0))
                      .map(([k, v]) => (
                        <span key={k}><b>{k}</b>: {Array.isArray(v) ? v.join(" → ") : String(v)}</span>
                      ))}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
