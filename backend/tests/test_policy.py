from sqlalchemy import select

from app.models import Application
from app.services.policy import evaluate_access
from tests.conftest import EMMA, JOHN


def _app(db, slug):
    return db.scalars(select(Application).where(Application.slug == slug)).one()


def test_no_role_requested_recommends_default_least_privilege(db, employee):
    d = evaluate_access(db, employee(EMMA), _app(db, "finance-reporting"))
    assert d.eligible
    assert d.recommended_role == "viewer"
    assert d.allowed_roles == ["viewer", "analyst"]


def test_higher_allowed_role_requires_justification(db, employee):
    d = evaluate_access(db, employee(EMMA), _app(db, "finance-reporting"), "analyst")
    assert d.eligible and d.recommended_role == "analyst"
    assert d.requires_justification


def test_disallowed_role_is_downgraded(db, employee):
    d = evaluate_access(db, employee(EMMA), _app(db, "finance-reporting"), "admin")
    assert d.eligible
    assert d.recommended_role == "analyst"
    assert any("Downgraded" in r for r in d.reasons)


def test_department_without_policy_is_not_eligible(db, employee):
    d = evaluate_access(db, employee(JOHN), _app(db, "finance-reporting"))
    assert not d.eligible
    assert d.recommended_role is None


def test_wildcard_policy_applies_to_everyone(db, employee):
    d = evaluate_access(db, employee(JOHN), _app(db, "hr-portal"), "hr_admin")
    assert d.eligible and d.recommended_role == "self_service"


def test_unknown_role_is_ignored(db, employee):
    d = evaluate_access(db, employee(EMMA), _app(db, "finance-reporting"), "superuser")
    assert d.requested_role is None and d.recommended_role == "viewer"


def test_dry_run_endpoint(client, auth):
    res = client.post("/api/policy/evaluate", json={"application_slug": "cloud-console"}, headers=auth(JOHN))
    assert res.status_code == 200
    assert res.json()["recommended_role"] == "viewer"
