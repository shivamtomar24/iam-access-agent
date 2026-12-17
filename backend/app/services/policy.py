"""Policy engine: decides which role an employee may receive, following least privilege.

Rules
-----
1. A policy is looked up for (application, employee.department); if none exists the
   wildcard policy (department="*") is used. No policy at all -> not eligible.
2. No role requested -> recommend the policy's default role (the least-privileged
   role that department normally needs).
3. Requested role is allowed:
     - at or below the default role -> recommend it.
     - above the default role -> recommend it, but a business justification is required.
4. Requested role is NOT allowed -> downgrade to the most privileged allowed role that is
   still below the requested one (or the default role).
5. If the employee already holds an equal or higher role, a new request is not needed.
"""
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AccessGrant, AccessPolicy, Application, Employee


@dataclass
class PolicyDecision:
    eligible: bool
    application: str
    application_name: str
    department: str
    requested_role: str | None
    recommended_role: str | None
    allowed_roles: list[str] = field(default_factory=list)
    requires_justification: bool = False
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class PolicyViolation(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def find_policy(db: Session, application: Application, department: str) -> AccessPolicy | None:
    policies = db.scalars(
        select(AccessPolicy).where(
            AccessPolicy.application_id == application.id,
            AccessPolicy.department.in_([department, "*"]),
        )
    ).all()
    by_dept = {p.department: p for p in policies}
    return by_dept.get(department) or by_dept.get("*")


def active_grant(db: Session, employee: Employee, application: Application) -> AccessGrant | None:
    return db.scalars(
        select(AccessGrant).where(
            AccessGrant.employee_id == employee.id,
            AccessGrant.application_id == application.id,
            AccessGrant.active.is_(True),
        )
    ).first()


def evaluate_access(
    db: Session, employee: Employee, application: Application, requested_role: str | None = None
) -> PolicyDecision:
    levels = {r.name: r.privilege_level for r in application.roles}
    decision = PolicyDecision(
        eligible=False,
        application=application.slug,
        application_name=application.name,
        department=employee.department,
        requested_role=requested_role,
        recommended_role=None,
    )

    if requested_role and requested_role not in levels:
        decision.reasons.append(
            f"'{requested_role}' is not a role in {application.name} "
            f"(available: {', '.join(levels)}). Treating the request as role-unspecified."
        )
        requested_role = None
        decision.requested_role = None

    policy = find_policy(db, application, employee.department)
    if policy is None:
        decision.reasons.append(
            f"No access policy allows the {employee.department} department to use {application.name}. "
            f"Contact the application owner ({application.owner_department or 'IT'}) for an exception."
        )
        return decision

    allowed = sorted((r for r in policy.allowed_roles if r in levels), key=lambda r: levels[r])
    decision.allowed_roles = allowed
    default = policy.default_role
    scope = "all departments" if policy.department == "*" else f"the {policy.department} department"

    if requested_role is None:
        recommended = default
        decision.reasons.append(
            f"No specific role requested: recommending '{default}', the least-privileged role "
            f"that {scope} normally needs."
        )
    elif requested_role in allowed:
        recommended = requested_role
        if levels[requested_role] > levels[default]:
            decision.requires_justification = True
            decision.reasons.append(
                f"'{requested_role}' is permitted for {scope} but exceeds the default role "
                f"'{default}', so a business justification is required."
            )
        else:
            decision.reasons.append(f"'{requested_role}' is permitted for {scope}.")
    else:
        lower = [r for r in allowed if levels[r] < levels[requested_role]]
        recommended = lower[-1] if lower else default
        decision.reasons.append(
            f"'{requested_role}' is not permitted for {scope} (allowed: {', '.join(allowed)}). "
            f"Downgraded to '{recommended}' following least privilege."
        )

    decision.recommended_role = recommended

    existing = active_grant(db, employee, application)
    if existing and levels.get(existing.role_name, 0) >= levels[recommended]:
        decision.reasons.append(
            f"{employee.full_name} already holds '{existing.role_name}' in {application.name}; "
            "no new access is needed."
        )
        return decision

    if application.sensitivity == "high":
        decision.reasons.append(
            f"{application.name} is a high-sensitivity system: access is subject to quarterly review."
        )
    if policy.notes:
        decision.reasons.append(f"Policy note: {policy.notes}")

    decision.eligible = True
    return decision
