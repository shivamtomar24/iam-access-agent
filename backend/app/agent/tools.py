"""Tools the agent can call. Every tool runs server-side with the *authenticated* user's
identity, so the LLM can never act on behalf of somebody else or bypass the policy engine."""
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AccessGrant, AccessRequest, Application, Employee
from app.services.policy import PolicyViolation, evaluate_access, find_policy
from app.services.requests import create_access_request

STOPWORDS = {
    "the", "a", "an", "to", "for", "i", "me", "my", "need", "access", "app", "application", "system",
    "please", "because", "am", "is", "of", "and", "on", "in", "team", "joining", "want", "would",
    "like", "can", "get", "give", "with", "role", "tool", "portal",
}


@dataclass
class ToolContext:
    db: Session
    user: Employee
    original_message: str = ""
    decision: dict | None = None
    created_request: AccessRequest | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 1}


def match_applications(text: str, apps: list[Application]) -> list[tuple[int, Application]]:
    """Score applications against free text (exact alias/name phrases weigh most)."""
    lowered = f" {' '.join(re.findall(r'[a-z0-9]+', text.lower()))} "
    words = _tokens(text)
    scored = []
    for app in apps:
        score = 0
        for phrase in [app.name, app.slug.replace("-", " "), *app.aliases]:
            norm = " ".join(re.findall(r"[a-z0-9]+", phrase.lower()))
            if norm and f" {norm} " in lowered:
                score += 3 * len(norm.split())
        score += len(words & _tokens(app.name + " " + " ".join(app.aliases)))
        if score:
            scored.append((score, app))
    return sorted(scored, key=lambda s: -s[0])


def _app_brief(app: Application) -> dict:
    return {
        "slug": app.slug,
        "name": app.name,
        "description": app.description,
        "sensitivity": app.sensitivity,
        "roles": [{"name": r.name, "privilege_level": r.privilege_level, "description": r.description} for r in app.roles],
    }


def _get_app(db: Session, slug: str) -> Application | None:
    return db.scalars(select(Application).where(Application.slug == slug)).first()


# ---------------------------------------------------------------- tool implementations
def get_requester_profile(ctx: ToolContext) -> dict:
    u = ctx.user
    grants = ctx.db.scalars(
        select(AccessGrant).where(AccessGrant.employee_id == u.id, AccessGrant.active.is_(True))
    ).all()
    return {
        "name": u.full_name,
        "email": u.email,
        "department": u.department,
        "job_title": u.job_title,
        "manager": u.manager.full_name if u.manager else None,
        "current_access": [{"application": g.application.slug, "role": g.role_name} for g in grants],
    }


def search_applications(ctx: ToolContext, query: str) -> dict:
    apps = list(ctx.db.scalars(select(Application)).all())
    matches = match_applications(query, apps)
    if not matches:
        return {"matches": [], "catalog": [{"slug": a.slug, "name": a.name} for a in apps]}
    return {"matches": [_app_brief(a) for _, a in matches[:3]]}


def get_access_policy(ctx: ToolContext, application_slug: str) -> dict:
    app = _get_app(ctx.db, application_slug)
    if app is None:
        return {"error": f"Unknown application '{application_slug}'"}
    policy = find_policy(ctx.db, app, ctx.user.department)
    return {
        "application": _app_brief(app),
        "requester_department": ctx.user.department,
        "policy": None if policy is None else {
            "department": policy.department,
            "allowed_roles": policy.allowed_roles,
            "default_role": policy.default_role,
            "notes": policy.notes,
        },
    }


def recommend_role(ctx: ToolContext, application_slug: str, requested_role: str | None = None) -> dict:
    app = _get_app(ctx.db, application_slug)
    if app is None:
        return {"error": f"Unknown application '{application_slug}'"}
    ctx.decision = evaluate_access(ctx.db, ctx.user, app, requested_role or None).to_dict()
    return ctx.decision


def submit_access_request(
    ctx: ToolContext, application_slug: str, role: str, justification: str, explanation: str = ""
) -> dict:
    if ctx.created_request is not None:
        return {"submitted": False, "reasons": ["A request was already submitted in this turn."]}
    app = _get_app(ctx.db, application_slug)
    if app is None:
        return {"submitted": False, "reasons": [f"Unknown application '{application_slug}'"]}
    try:
        # The policy engine re-evaluates server-side: the LLM cannot escalate privileges.
        req = create_access_request(
            ctx.db, ctx.user, app, requested_role=role, justification=justification,
            original_text=ctx.original_message, ai_explanation=explanation, created_via="agent",
        )
    except PolicyViolation as exc:
        return {"submitted": False, "reasons": exc.reasons}
    if ctx.decision and ctx.decision.get("application") == application_slug:
        # keep what the employee actually asked for (may be "unspecified") for the approver's view
        req.requested_role = ctx.decision.get("requested_role")
        ctx.db.commit()
    ctx.created_request = req
    return {
        "submitted": True,
        "request_id": req.id,
        "status": req.status,
        "role": req.recommended_role,
        "approver": ctx.user.manager.full_name if ctx.user.manager else "an IAM administrator",
    }


TOOL_FUNCTIONS = {
    "get_requester_profile": get_requester_profile,
    "search_applications": search_applications,
    "get_access_policy": get_access_policy,
    "recommend_role": recommend_role,
    "submit_access_request": submit_access_request,
}


def execute_tool(ctx: ToolContext, name: str, arguments: dict[str, Any]) -> Any:
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        result: Any = {"error": f"Unknown tool '{name}'"}
    else:
        try:
            result = fn(ctx, **arguments)
        except TypeError as exc:  # bad arguments from the model
            result = {"error": f"Invalid arguments for {name}: {exc}"}
    ctx.trace.append({"name": name, "arguments": arguments, "result": result})
    return result


# ---------------------------------------------------------------- OpenAI tool schemas
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_requester_profile",
            "description": "Get the authenticated employee's department, job title, manager and current access.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_applications",
            "description": "Find internal applications matching a free-text name or description.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Application name or description"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_access_policy",
            "description": "Retrieve the access policy that applies to the requester's department for an application.",
            "parameters": {
                "type": "object",
                "properties": {"application_slug": {"type": "string"}},
                "required": ["application_slug"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_role",
            "description": "Run the policy engine to get the least-privilege role recommendation and eligibility.",
            "parameters": {
                "type": "object",
                "properties": {
                    "application_slug": {"type": "string"},
                    "requested_role": {
                        "type": ["string", "null"],
                        "description": "Role name the employee explicitly asked for, or null if unspecified.",
                    },
                },
                "required": ["application_slug"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_access_request",
            "description": "Submit an access request for manager approval. Only call when recommend_role says eligible.",
            "parameters": {
                "type": "object",
                "properties": {
                    "application_slug": {"type": "string"},
                    "role": {"type": "string", "description": "The recommended role from recommend_role."},
                    "justification": {"type": "string", "description": "Business reason in the employee's words."},
                    "explanation": {"type": "string", "description": "Short explanation of the recommendation for the approver."},
                },
                "required": ["application_slug", "role", "justification"],
            },
        },
    },
]
