"""The access-request agent.

Two interchangeable strategies share the same tools:
* OpenAIAgent  - an LLM decides which tools to call (function calling loop).
* RuleBasedAgent - a deterministic pipeline used when no OPENAI_API_KEY is configured
  (or the API fails), so the app and tests work fully offline.
"""
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools import TOOL_SCHEMAS, ToolContext, execute_tool, match_applications
from app.config import get_settings
from app.models import Application, Employee
from app.services import audit

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an Identity & Access Management (IAM) assistant for ACME Corp.
You help employees request access to internal applications.

Workflow - always follow it:
1. Call get_requester_profile to learn who is asking.
2. Identify the application with search_applications. If it is ambiguous, ask the user to clarify.
3. Call get_access_policy and then recommend_role. Pass requested_role ONLY if the user explicitly
   asked for a specific permission level (map words like "read/view" to the lowest role, "edit/write"
   to the middle role and "admin/full access" to the highest role of that application).
4. If recommend_role says eligible, call submit_access_request with the recommended role, the user's
   business justification (in their words) and a one-sentence explanation for the approver.
   If a justification is required but the user gave none, ask for it instead of submitting.
5. Reply to the user: which application and role, why (least privilege + policy), and that the
   request now awaits approval from their manager. If not eligible, explain why and what to do.

Rules: never claim access has been granted - only a human approver can approve. Never invent
applications, roles or policies. Keep replies concise (max ~120 words), plain text, no markdown."""


@dataclass
class AgentResult:
    reply: str
    mode: str
    ctx: ToolContext


class RuleBasedAgent:
    mode = "rule-based"

    TIERS = [
        (3, r"\b(admin|administrator|full access|owner|superuser|manage users)\b"),
        (2, r"\b(edit|write|modify|create|update|change|process|contribute|push|analy[sz]e|analysis)\b"),
        (1, r"\b(view|read|see|look at|read[- ]only|viewer|browse)\b"),
    ]

    def __init__(self, db: Session, user: Employee):
        self.db, self.user = db, user

    def _detect_role(self, text: str, app: Application) -> str | None:
        lowered = text.lower()
        for role in sorted(app.roles, key=lambda r: -r.privilege_level):
            if re.search(rf"\b{re.escape(role.name.replace('_', ' '))}\b", lowered.replace("_", " ")):
                return role.name
        for tier, pattern in self.TIERS:
            if re.search(pattern, lowered):
                candidates = [r for r in app.roles if r.privilege_level <= tier] or list(app.roles)
                return max(candidates, key=lambda r: r.privilege_level).name
        return None

    def run(self, message: str, history: list[dict[str, str]]) -> AgentResult:
        ctx = ToolContext(self.db, self.user, original_message=message)
        profile = execute_tool(ctx, "get_requester_profile", {})

        search = execute_tool(ctx, "search_applications", {"query": message})
        if not search["matches"]:
            # fall back to earlier user turns, e.g. "the finance one" -> "yes, viewer please"
            for turn in reversed(history):
                if turn["role"] == "user" and match_applications(turn["content"], list(self.db.scalars(select(Application)))):
                    search = execute_tool(ctx, "search_applications", {"query": turn["content"]})
                    break
        if not search["matches"]:
            names = ", ".join(a["name"] for a in search.get("catalog", []))
            return AgentResult(
                f"I couldn't tell which application you need. Available applications: {names}. "
                "Which one should I request, and what do you need to do in it?",
                self.mode, ctx,
            )

        slug = search["matches"][0]["slug"]
        app = self.db.scalars(select(Application).where(Application.slug == slug)).one()
        requested = self._detect_role(message, app)
        execute_tool(ctx, "get_access_policy", {"application_slug": slug})
        decision = execute_tool(ctx, "recommend_role", {"application_slug": slug, "requested_role": requested})

        intro = (
            f"You ({profile['department']}) asked for access to {app.name}"
            + (f" with the '{requested}' role." if requested else " without naming a specific role.")
        )
        reasons = " ".join(decision["reasons"])
        if not decision["eligible"]:
            return AgentResult(f"{intro} I can't submit this request: {reasons}", self.mode, ctx)

        explanation = (
            f"Recommended '{decision['recommended_role']}' for {app.name} based on the "
            f"{profile['department']} policy (least privilege)."
        )
        submitted = execute_tool(ctx, "submit_access_request", {
            "application_slug": slug,
            "role": decision["recommended_role"],
            "justification": message,
            "explanation": explanation,
        })
        if not submitted["submitted"]:
            return AgentResult(f"{intro} The request was not submitted: {' '.join(submitted['reasons'])}", self.mode, ctx)

        return AgentResult(
            f"{intro} I recommend the '{decision['recommended_role']}' role. {reasons} "
            f"I've submitted request #{submitted['request_id']} for approval by {submitted['approver']}. "
            "Access will be provisioned automatically once it is approved.",
            self.mode, ctx,
        )


class OpenAIAgent:
    mode = "openai"

    def __init__(self, db: Session, user: Employee, client: Any = None):
        settings = get_settings()
        self.db, self.user = db, user
        self.model = settings.openai_model
        self.max_steps = settings.agent_max_steps
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key)
        self.client = client

    def run(self, message: str, history: list[dict[str, str]]) -> AgentResult:
        ctx = ToolContext(self.db, self.user, original_message=message)
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += [{"role": t["role"], "content": t["content"]} for t in history]
        messages.append({"role": "user", "content": message})

        for _ in range(self.max_steps):
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=TOOL_SCHEMAS, tool_choice="auto", temperature=0,
            )
            msg = response.choices[0].message
            if not msg.tool_calls:
                return AgentResult((msg.content or "").strip(), self.mode, ctx)

            messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls
                ],
            })
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = execute_tool(ctx, tc.function.name, args)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result, default=str)})

        return AgentResult("I couldn't finish processing this request. Please rephrase it.", self.mode, ctx)


def run_agent(db: Session, user: Employee, message: str, history: list[dict[str, str]], client: Any = None) -> AgentResult:
    settings = get_settings()
    result: AgentResult | None = None
    if settings.openai_api_key or client is not None:
        try:
            result = OpenAIAgent(db, user, client).run(message, history)
        except Exception:  # network/auth/rate-limit problems -> degrade gracefully
            logger.exception("OpenAI agent failed; falling back to rule-based agent")
            db.rollback()
    if result is None:
        result = RuleBasedAgent(db, user).run(message, history)

    audit.record(
        db, user.email, "agent.request_interpreted", "agent_session", None,
        {
            "message": message,
            "mode": result.mode,
            "tools_called": [t["name"] for t in result.ctx.trace],
            "recommended_role": (result.ctx.decision or {}).get("recommended_role"),
            "request_id": result.ctx.created_request.id if result.ctx.created_request else None,
        },
    )
    db.commit()
    return result
