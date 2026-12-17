"""Pydantic request/response schemas."""
from datetime import datetime
import re
from typing import Any, Literal

from pydantic import (  # pyright: ignore[reportMissingImports]  # type: ignore[import-not-found]
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

LOW_EFFORT_JUSTIFICATIONS = {
    "test",
    "testing",
    "none",
    "n/a",
    "na",
    "asdf",
    "need access",
    "want access",
    "please approve",
    "for work",
    "urgent",
}


def validate_business_justification(value: str) -> str:
    """Ensure business justifications are substantive and free of placeholder text."""
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < 15:
        raise ValueError("Business justification must be at least 15 characters long.")
    if cleaned.lower() in LOW_EFFORT_JUSTIFICATIONS:
        raise ValueError("Business justification is too generic. Explain your team, task, or project need.")
    words = re.findall(r"[A-Za-z0-9_-]+", cleaned)
    if len(words) < 3:
        raise ValueError("Business justification must contain at least 3 meaningful words.")
    if len(set(w.lower() for w in words)) < 2:
        raise ValueError("Business justification cannot consist of repeated words.")
    return cleaned


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Employees ----------
class EmployeeBrief(ORMModel):
    id: int
    email: str
    full_name: str
    department: str


class EmployeeOut(EmployeeBrief):
    job_title: str
    system_role: str
    manager_id: int | None
    is_active: bool


class EmployeeCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    department: str = Field(min_length=1, max_length=100)
    job_title: str = ""
    system_role: Literal["employee", "manager", "admin"] = "employee"
    manager_id: int | None = None
    password: str = Field(min_length=8)


# ---------- Applications & policies ----------
class AppRoleOut(ORMModel):
    name: str
    description: str
    privilege_level: int


class AppRoleIn(BaseModel):
    name: str
    description: str = ""
    privilege_level: int = Field(ge=1, le=10)


class ApplicationBrief(ORMModel):
    id: int
    slug: str
    name: str


class ApplicationOut(ApplicationBrief):
    description: str
    owner_department: str
    sensitivity: str
    aliases: list[str]
    roles: list[AppRoleOut]


class ApplicationCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    description: str = ""
    owner_department: str = ""
    sensitivity: Literal["low", "medium", "high"] = "medium"
    aliases: list[str] = []
    roles: list[AppRoleIn] = Field(min_length=1)


class PolicyOut(ORMModel):
    id: int
    department: str
    allowed_roles: list[str]
    default_role: str
    notes: str


class PolicyCreate(BaseModel):
    department: str
    allowed_roles: list[str] = Field(min_length=1)
    default_role: str
    notes: str = ""


class PolicyEvaluationIn(BaseModel):
    application_slug: str
    requested_role: str | None = None


class PolicyDecisionOut(BaseModel):
    eligible: bool
    application: str
    application_name: str
    department: str
    requested_role: str | None
    recommended_role: str | None
    allowed_roles: list[str]
    requires_justification: bool
    reasons: list[str]


# ---------- Access requests ----------
class AccessRequestCreate(BaseModel):
    application_slug: str
    requested_role: str | None = None
    justification: str = Field(min_length=15, max_length=2000)

    @field_validator("justification")
    @classmethod
    def check_justification(cls, v: str) -> str:
        return validate_business_justification(v)


class DecisionIn(BaseModel):
    comment: str = Field(default="", max_length=2000)
    granted_role: str | None = None  # approver may approve a lower role than recommended


class AccessRequestOut(ORMModel):
    id: int
    requester: EmployeeBrief
    application: ApplicationBrief
    requested_role: str | None
    recommended_role: str
    granted_role: str | None
    justification: str
    original_text: str
    ai_explanation: str
    policy_reasons: list[str]
    created_via: str
    status: str
    approver: EmployeeBrief | None
    decision_comment: str
    created_at: datetime
    decided_at: datetime | None


class AccessGrantOut(ORMModel):
    id: int
    application: ApplicationBrief
    role_name: str
    external_account_id: str
    active: bool
    granted_at: datetime


# ---------- Audit ----------
class AuditLogOut(ORMModel):
    id: int
    created_at: datetime
    actor_email: str
    action: str
    entity_type: str
    entity_id: str | None
    details: dict[str, Any]


# ---------- Agent ----------
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AgentChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class ToolCallTrace(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: Any


class AgentChatOut(BaseModel):
    reply: str
    mode: Literal["openai", "rule-based"]
    decision: PolicyDecisionOut | None = None
    access_request: AccessRequestOut | None = None
    tool_calls: list[ToolCallTrace] = []