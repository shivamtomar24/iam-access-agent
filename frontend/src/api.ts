import type {
  AccessGrant,
  AccessRequest,
  AgentResponse,
  Application,
  AuditLog,
  Employee,
} from "./types";

const TOKEN_KEY = "iam_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string, public reasons: string[] = []) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof URLSearchParams)) headers.set("Content-Type", "application/json");

  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = body.detail;
    if (res.status === 401) tokenStore.clear();
    if (detail && typeof detail === "object" && "reasons" in detail) {
      throw new ApiError(res.status, detail.message, detail.reasons);
    }
    throw new ApiError(res.status, typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  async login(email: string, password: string) {
    const body = new URLSearchParams({ username: email, password });
    const { access_token } = await request<{ access_token: string }>("/api/auth/token", { method: "POST", body });
    tokenStore.set(access_token);
  },
  me: () => request<Employee>("/api/auth/me"),
  applications: () => request<Application[]>("/api/applications"),
  myRequests: () => request<AccessRequest[]>("/api/access-requests?scope=mine"),
  teamRequests: () => request<AccessRequest[]>("/api/access-requests?scope=team"),
  myGrants: () => request<AccessGrant[]>("/api/employees/me/grants"),
  pendingApprovals: () => request<AccessRequest[]>("/api/access-requests/pending-approvals"),
  approve: (id: number, comment: string, granted_role?: string) =>
    request<AccessRequest>(`/api/access-requests/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ comment, granted_role: granted_role || null }),
    }),
  reject: (id: number, comment: string) =>
    request<AccessRequest>(`/api/access-requests/${id}/reject`, { method: "POST", body: JSON.stringify({ comment }) }),
  auditLogs: (action?: string) =>
    request<AuditLog[]>(`/api/audit-logs?limit=200${action ? `&action=${encodeURIComponent(action)}` : ""}`),
  chat: (message: string, history: { role: "user" | "assistant"; content: string }[]) =>
    request<AgentResponse>("/api/agent/chat", { method: "POST", body: JSON.stringify({ message, history }) }),
};
