from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_manager
from app.models import AuditLog, Employee
from app.schemas import AuditLogOut

router = APIRouter(prefix="/api/audit-logs", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    action: str | None = Query(None, description="Filter by action prefix, e.g. 'access_request'"),
    actor: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    _: Employee = Depends(require_manager),
    db: Session = Depends(get_db),
):
    query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if action:
        query = query.where(AuditLog.action.startswith(action))
    if actor:
        query = query.where(AuditLog.actor_email == actor)
    return db.scalars(query).all()
