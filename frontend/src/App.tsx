import { useCallback, useEffect, useState } from "react";
import { api, tokenStore } from "./api";
import { Approvals } from "./pages/Approvals";
import { Assistant } from "./pages/Assistant";
import { AuditLogPage } from "./pages/AuditLogPage";
import { Catalog } from "./pages/Catalog";
import { Login } from "./pages/Login";
import { MyAccess } from "./pages/MyAccess";
import type { Employee } from "./types";

type Tab = "assistant" | "access" | "approvals" | "audit" | "catalog";

export default function App() {
  const [user, setUser] = useState<Employee | null>(null);
  const [checking, setChecking] = useState(true);
  const [tab, setTab] = useState<Tab>("assistant");
  const [pendingCount, setPendingCount] = useState(0);

  const isApprover = user?.system_role === "manager" || user?.system_role === "admin";

  const loadUser = useCallback(() => {
    if (!tokenStore.get()) { setChecking(false); return; }
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setChecking(false));
  }, []);
  useEffect(loadUser, [loadUser]);

  const refreshPending = useCallback(() => {
    if (isApprover) api.pendingApprovals().then((p) => setPendingCount(p.length)).catch(() => undefined);
  }, [isApprover]);
  useEffect(refreshPending, [refreshPending, tab]);

  if (checking) return null;
  if (!user) return <Login onLogin={loadUser} />;

  const tabs: { id: Tab; label: string; show: boolean }[] = [
    { id: "assistant", label: "AI Assistant", show: true },
    { id: "access", label: "My Access", show: true },
    { id: "approvals", label: "Approvals", show: isApprover },
    { id: "audit", label: "Audit Log", show: isApprover },
    { id: "catalog", label: "Applications", show: true },
  ];

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">◆</span> IAM Access Agent</div>
        <nav>
          {tabs.filter((t) => t.show).map((t) => (
            <button key={t.id} className={tab === t.id ? "active" : ""} onClick={() => setTab(t.id)}>
              {t.label}
              {t.id === "approvals" && pendingCount > 0 && <span className="count">{pendingCount}</span>}
            </button>
          ))}
        </nav>
        <div className="user">
          <div className="avatar">{user.full_name.split(" ").map((p) => p[0]).join("")}</div>
          <div>
            <div className="name">{user.full_name}</div>
            <div className="muted small">{user.department} · {user.system_role}</div>
          </div>
          <button className="btn btn-ghost small" onClick={() => { tokenStore.clear(); setUser(null); setTab("assistant"); }}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="content">
        {tab === "assistant" && <Assistant />}
        {tab === "access" && <MyAccess />}
        {tab === "approvals" && isApprover && <Approvals onChange={refreshPending} />}
        {tab === "audit" && isApprover && <AuditLogPage />}
        {tab === "catalog" && <Catalog />}
      </main>
    </div>
  );
}
