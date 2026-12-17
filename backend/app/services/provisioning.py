"""Simulated provisioning connector.

In a real deployment this module would call SCIM / the target application's admin API.
Here it creates an AccessGrant row and a fake external account id.
"""
import uuid

from sqlalchemy.orm import Session

from app.models import AccessGrant, AccessRequest
from app.services import audit
from app.services.policy import active_grant


def provision(db: Session, request: AccessRequest, role_name: str) -> AccessGrant:
    employee, application = request.requester, request.application

    previous = active_grant(db, employee, application)
    if previous:
        previous.active = False
        audit.record(
            db, "provisioning-service", "access.superseded", "access_grant", previous.id,
            {"application": application.slug, "old_role": previous.role_name, "new_role": role_name},
        )

    grant = AccessGrant(
        employee_id=employee.id,
        application_id=application.id,
        role_name=role_name,
        request_id=request.id,
        external_account_id=f"{application.slug}-{uuid.uuid4().hex[:10]}",
    )
    db.add(grant)
    db.flush()
    audit.record(
        db, "provisioning-service", "access.provisioned", "access_grant", grant.id,
        {
            "request_id": request.id,
            "employee": employee.email,
            "application": application.slug,
            "role": role_name,
            "external_account_id": grant.external_account_id,
            "connector": "simulated",
        },
    )
    return grant
