"""Access-request workflow: submit -> manager approval -> provisioning."""
from sqlalchemy.orm import Session

from app.models import (
    AccessPolicy,
    AccessRequest,
    Application,
    Employee,
    RequestStatus,
    SystemRole,
    utcnow,
)
from app.services import audit, provisioning
from app.services.policy import PolicyViolation, evaluate_access, find_policy


class WorkflowError(Exception):
    """Raised for invalid state transitions or unauthorized approvals."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def create_access_request(
    db: Session,
    requester: Employee,
    application: Application,
    requested_role: str | None,
    justification: str = "",
    original_text: str = "",
    ai_explanation: str = "",
    created_via: str = "form",
) -> AccessRequest:
    decision = evaluate_access(db, requester, application, requested_role)
    if not decision.eligible:
        raise PolicyViolation(decision.reasons)
    if decision.requires_justification and not justification.strip():
        raise PolicyViolation(decision.reasons + ["A business justification must be provided."])

    duplicate = (
        db.query(AccessRequest)
        .filter_by(requester_id=requester.id, application_id=application.id, status=RequestStatus.PENDING.value)
        .first()
    )
    if duplicate:
        raise PolicyViolation([f"Request #{duplicate.id} for {application.name} is already pending approval."])

    req = AccessRequest(
        requester_id=requester.id,
        application_id=application.id,
        requested_role=decision.requested_role,
        recommended_role=decision.recommended_role,
        justification=justification.strip(),
        original_text=original_text,
        ai_explanation=ai_explanation,
        policy_reasons=decision.reasons,
        created_via=created_via,
    )
    db.add(req)
    db.flush()
    audit.record(
        db, requester.email, "access_request.created", "access_request", req.id,
        {
            "application": application.slug,
            "requested_role": decision.requested_role,
            "recommended_role": decision.recommended_role,
            "created_via": created_via,
            "approver": requester.manager.email if requester.manager else "any admin",
        },
    )
    db.commit()
    db.refresh(req)
    return req


def can_approve(approver: Employee, request: AccessRequest) -> bool:
    if approver.id == request.requester_id:
        return False  # segregation of duties: nobody approves their own access
    if approver.system_role == SystemRole.ADMIN.value:
        return True
    return approver.system_role == SystemRole.MANAGER.value and request.requester.manager_id == approver.id


def _get_pending(db: Session, request_id: int, approver: Employee) -> AccessRequest:
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise WorkflowError("Access request not found", 404)
    if not can_approve(approver, req):
        raise WorkflowError("You are not authorized to decide on this request", 403)
    if req.status != RequestStatus.PENDING.value:
        raise WorkflowError(f"Request is already {req.status}", 409)
    return req


def approve_request(
    db: Session, request_id: int, approver: Employee, comment: str = "", granted_role: str | None = None
) -> AccessRequest:
    req = _get_pending(db, request_id, approver)
    role = granted_role or req.recommended_role

    if role != req.recommended_role:
        policy: AccessPolicy | None = find_policy(db, req.application, req.requester.department)
        if policy is None or role not in policy.allowed_roles:
            raise WorkflowError(f"Role '{role}' is not allowed by policy for this requester", 422)

    req.status = RequestStatus.APPROVED.value
    req.approver_id = approver.id
    req.decision_comment = comment
    req.decided_at = utcnow()
    req.granted_role = role
    audit.record(
        db, approver.email, "access_request.approved", "access_request", req.id,
        {"granted_role": role, "comment": comment},
    )

    provisioning.provision(db, req, role)
    req.status = RequestStatus.PROVISIONED.value
    db.commit()
    db.refresh(req)
    return req


def reject_request(db: Session, request_id: int, approver: Employee, comment: str = "") -> AccessRequest:
    req = _get_pending(db, request_id, approver)
    req.status = RequestStatus.REJECTED.value
    req.approver_id = approver.id
    req.decision_comment = comment
    req.decided_at = utcnow()
    audit.record(db, approver.email, "access_request.rejected", "access_request", req.id, {"comment": comment})
    db.commit()
    db.refresh(req)
    return req
