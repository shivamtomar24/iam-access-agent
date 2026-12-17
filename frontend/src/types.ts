export type SystemRole = "employee" | "manager" | "admin";
export type RequestStatus = "pending" | "approved" | "rejected" | "provisioned";

export interface EmployeeBrief {
  id: number;
  email: string;
  full_name: string;
  department: string;
}

export interface Employee extends EmployeeBrief {
  job_title: string;
  system_role: SystemRole;
  manager_id: number | null;
  is_active: boolean;
}

export interface ApplicationBrief {
  id: number;
  slug: string;
  name: string;
}

export interface Application extends ApplicationBrief {
  description: string;
  owner_department: string;
  sensitivity: "low" | "medium" | "high";
  aliases: string[];
  roles: { name: string; description: string; privilege_level: number }[];
}

export interface PolicyDecision {
  eligible: boolean;
  application: string;
  application_name: string;
  department: string;
  requested_role: string | null;
  recommended_role: string | null;
  allowed_roles: string[];
  requires_justification: boolean;
  reasons: string[];
}

export interface AccessRequest {
  id: number;
  requester: EmployeeBrief;
  application: ApplicationBrief;
  requested_role: string | null;
  recommended_role: string;
  granted_role: string | null;
  justification: string;
  original_text: string;
  ai_explanation: string;
  policy_reasons: string[];
  created_via: "form" | "agent";
  status: RequestStatus;
  approver: EmployeeBrief | null;
  decision_comment: string;
  created_at: string;
  decided_at: string | null;
}

export interface AccessGrant {
  id: number;
  application: ApplicationBrief;
  role_name: string;
  external_account_id: string;
  active: boolean;
  granted_at: string;
}

export interface AuditLog {
  id: number;
  created_at: string;
  actor_email: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  details: Record<string, unknown>;
}

export interface ToolCall {
  name: string;
  arguments: Record<string, unknown>;
  result: unknown;
}

export interface AgentResponse {
  reply: string;
  mode: "openai" | "rule-based";
  decision: PolicyDecision | null;
  access_request: AccessRequest | null;
  tool_calls: ToolCall[];
}
