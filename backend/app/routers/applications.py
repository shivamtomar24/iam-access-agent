from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import AccessPolicy, Application, AppRole, Employee
from app.schemas import (
    ApplicationCreate,
    ApplicationOut,
    PolicyCreate,
    PolicyDecisionOut,
    PolicyEvaluationIn,
    PolicyOut,
)
from app.services import audit
from app.services.policy import evaluate_access

router = APIRouter(prefix="/api", tags=["applications & policies"])


def _app_or_404(db: Session, slug: str) -> Application:
    app = db.scalars(select(Application).where(Application.slug == slug)).first()
    if app is None:
        raise HTTPException(404, "Application not found")
    return app


@router.get("/applications", response_model=list[ApplicationOut])
def list_applications(_: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Application).order_by(Application.name)).all()


@router.get("/applications/{slug}", response_model=ApplicationOut)
def get_application(slug: str, _: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    return _app_or_404(db, slug)


@router.post("/applications", response_model=ApplicationOut, status_code=201)
def create_application(body: ApplicationCreate, admin: Employee = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalars(select(Application).where(Application.slug == body.slug)).first():
        raise HTTPException(409, "Application slug already exists")
    app = Application(**body.model_dump(exclude={"roles"}), roles=[AppRole(**r.model_dump()) for r in body.roles])
    db.add(app)
    db.flush()
    audit.record(db, admin.email, "application.created", "application", app.id, {"slug": app.slug})
    db.commit()
    db.refresh(app)
    return app


@router.get("/applications/{slug}/policies", response_model=list[PolicyOut])
def list_policies(slug: str, _: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    return _app_or_404(db, slug).policies


@router.put("/applications/{slug}/policies", response_model=PolicyOut)
def upsert_policy(slug: str, body: PolicyCreate, admin: Employee = Depends(require_admin), db: Session = Depends(get_db)):
    app = _app_or_404(db, slug)
    role_names = {r.name for r in app.roles}
    unknown = set(body.allowed_roles) - role_names
    if unknown:
        raise HTTPException(422, f"Unknown roles: {', '.join(sorted(unknown))}")
    if body.default_role not in body.allowed_roles:
        raise HTTPException(422, "default_role must be one of allowed_roles")

    policy = next((p for p in app.policies if p.department == body.department), None)
    action = "policy.updated" if policy else "policy.created"
    if policy is None:
        policy = AccessPolicy(application_id=app.id, department=body.department, default_role=body.default_role)
        db.add(policy)
    policy.allowed_roles = body.allowed_roles
    policy.default_role = body.default_role
    policy.notes = body.notes
    db.flush()
    audit.record(db, admin.email, action, "access_policy", policy.id, {"application": slug, **body.model_dump()})
    db.commit()
    return policy


@router.post("/policy/evaluate", response_model=PolicyDecisionOut)
def evaluate(body: PolicyEvaluationIn, user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dry-run the policy engine for the current user (no request is created)."""
    app = _app_or_404(db, body.application_slug)
    return evaluate_access(db, user, app, body.requested_role).to_dict()
