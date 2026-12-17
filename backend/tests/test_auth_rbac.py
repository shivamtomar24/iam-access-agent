from tests.conftest import ALICE, EMMA, MARIA


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["agent_mode"] == "rule-based"


def test_login_and_me(client, auth):
    res = client.get("/api/auth/me", headers=auth(EMMA))
    assert res.status_code == 200
    body = res.json()
    assert body["email"] == EMMA
    assert body["department"] == "Finance"
    assert "hashed_password" not in body


def test_login_wrong_password_is_rejected_and_audited(client, auth):
    res = client.post("/api/auth/token", data={"username": EMMA, "password": "wrong"})
    assert res.status_code == 401
    logs = client.get("/api/audit-logs?action=auth.login_failed", headers=auth(ALICE)).json()
    assert logs and logs[0]["actor_email"] == EMMA


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/applications").status_code == 401
    assert client.get("/api/applications", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_employee_cannot_access_manager_endpoints(client, auth):
    assert client.get("/api/access-requests/pending-approvals", headers=auth(EMMA)).status_code == 403
    assert client.get("/api/audit-logs", headers=auth(EMMA)).status_code == 403
    assert client.get("/api/employees", headers=auth(EMMA)).status_code == 403


def test_manager_sees_only_own_team(client, auth):
    emails = {e["email"] for e in client.get("/api/employees", headers=auth(MARIA)).json()}
    assert emails == {MARIA, EMMA}


def test_only_admin_can_create_applications_and_policies(client, auth):
    payload = {"slug": "wiki", "name": "Wiki", "roles": [{"name": "reader", "privilege_level": 1}]}
    assert client.post("/api/applications", json=payload, headers=auth(MARIA)).status_code == 403
    assert client.post("/api/applications", json=payload, headers=auth(ALICE)).status_code == 201

    policy = {"department": "*", "allowed_roles": ["reader"], "default_role": "reader"}
    assert client.put("/api/applications/wiki/policies", json=policy, headers=auth(ALICE)).status_code == 200
    bad = {"department": "*", "allowed_roles": ["god_mode"], "default_role": "god_mode"}
    assert client.put("/api/applications/wiki/policies", json=bad, headers=auth(ALICE)).status_code == 422
