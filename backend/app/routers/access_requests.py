from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_manager
from app.models import AccessRequest, Application, Employee, RequestStatus, SystemRole
from app.schemas import AccessRequestCreate, AccessRequestOut, DecisionIn
from app.services.policy import PolicyViolation
from app.services.requests import (
    WorkflowError,
    approve_request,
    can_approve,
    create_access_request,
    reject_request,
)

router = APIRouter(prefix="/api/access-requests", tags=["access requests"])


@router.post("", response_model=AccessRequestOut, status_code=201)
def submit(body: AccessRequestCreate, user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.scalars(select(Application).where(Application.slug == body.application_slug)).first()
    if app is None:
        raise HTTPException(404, "Application not found")
    try:
        return create_access_request(db, user, app, body.requested_role, body.justification)
    except PolicyViolation as exc:
        raise HTTPException(422, {"message": "Request violates access policy", "reasons": exc.reasons}) from exc


@router.get("", response_model=list[AccessRequestOut])
def list_requests(
    scope: Literal["mine", "team", "all"] = "mine",
    status: RequestStatus | None = None,
    user: Employee = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(AccessRequest).join(AccessRequest.requester).order_by(AccessRequest.created_at.desc())
    if scope == "mine":
        query = query.where(AccessRequest.requester_id == user.id)
    elif scope == "team":
        if user.system_role == SystemRole.EMPLOYEE.value:
            raise HTTPException(403, "Insufficient permissions")
        query = query.where(Employee.manager_id == user.id)
    elif user.system_role != SystemRole.ADMIN.value:
        raise HTTPException(403, "Insufficient permissions")
    if status:
        query = query.where(AccessRequest.status == status.value)
    return db.scalars(query).all()


@router.get("/pending-approvals", response_model=list[AccessRequestOut])
def pending_approvals(user: Employee = Depends(require_manager), db: Session = Depends(get_db)):
    pending = db.scalars(
        select(AccessRequest)
        .where(AccessRequest.status == RequestStatus.PENDING.value)
        .order_by(AccessRequest.created_at)
    ).all()
    return [r for r in pending if can_approve(user, r)]


@router.get("/{request_id}", response_model=AccessRequestOut)
def get_request(request_id: int, user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise HTTPException(404, "Access request not found")
    if req.requester_id != user.id and not can_approve(user, req):
        raise HTTPException(403, "Insufficient permissions")
    return req


@router.post("/{request_id}/approve", response_model=AccessRequestOut)
def approve(request_id: int, body: DecisionIn, user: Employee = Depends(require_manager), db: Session = Depends(get_db)):
    try:
        return approve_request(db, request_id, user, body.comment, body.granted_role)
    except WorkflowError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/{request_id}/reject", response_model=AccessRequestOut)
def reject(request_id: int, body: DecisionIn, user: Employee = Depends(require_manager), db: Session = Depends(get_db)):
    try:
        return reject_request(db, request_id, user, body.comment)
    except WorkflowError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
