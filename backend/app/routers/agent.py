from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent.agent import run_agent
from app.database import get_db
from app.deps import get_current_user
from app.models import Employee
from app.schemas import AccessRequestOut, AgentChatIn, AgentChatOut, PolicyDecisionOut, ToolCallTrace

router = APIRouter(prefix="/api/agent", tags=["ai agent"])


@router.post("/chat", response_model=AgentChatOut)
def chat(body: AgentChatIn, user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send a natural-language access request to the AI agent."""
    result = run_agent(db, user, body.message, [t.model_dump() for t in body.history])
    ctx = result.ctx
    return AgentChatOut(
        reply=result.reply,
        mode=result.mode,
        decision=PolicyDecisionOut(**ctx.decision) if ctx.decision else None,
        access_request=AccessRequestOut.model_validate(ctx.created_request) if ctx.created_request else None,
        tool_calls=[ToolCallTrace(**t) for t in ctx.trace],
    )
