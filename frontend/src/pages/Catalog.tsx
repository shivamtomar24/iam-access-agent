import { useEffect, useState } from "react";
import { api } from "../api";
import type { Application } from "../types";

export function Catalog() {
  const [apps, setApps] = useState<Application[]>([]);
  useEffect(() => { api.applications().then(setApps).catch(() => undefined); }, []);

  return (
    <div className="stack">
      <h2 className="page-title">Application catalog</h2>
      <div className="catalog">
        {apps.map((a) => (
          <div key={a.slug} className="card">
            <div className="approval-head">
              <div className="title">{a.name}</div>
              <span className={`sens sens-${a.sensitivity}`}>{a.sensitivity}</span>
            </div>
            <p className="muted small">{a.description}</p>
            <div className="label">Roles (least → most privileged)</div>
            <ol className="roles">
              {a.roles.map((r) => <li key={r.name}><b>{r.name}</b> <span className="muted">— {r.description}</span></li>)}
            </ol>
            <div className="muted small">Owner: {a.owner_department}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
