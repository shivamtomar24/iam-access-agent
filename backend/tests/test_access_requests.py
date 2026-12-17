from tests.conftest import ALICE, EMMA, IVAN, JOHN, MARIA


def _submit(client, auth, email=EMMA, **body):
    payload = {"application_slug": "finance-reporting", **body}
    return client.post("/api/access-requests", json=payload, headers=auth(email))


def test_submit_creates_pending_request_with_recommendation(client, auth):
    res = _submit(client, auth, justification="Joining the finance team")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "pending"
    assert body["recommended_role"] == "viewer"
    assert body["requester"]["email"] == EMMA


def test_policy_violation_returns_422(client, auth):
    res = _submit(client, auth, email=JOHN)
    assert res.status_code == 422
    assert "reasons" in res.json()["detail"]


def test_elevated_role_without_justification_is_rejected(client, auth):
    assert _submit(client, auth, requested_role="analyst").status_code == 422
    assert _submit(client, auth, requested_role="analyst", justification="Month-end close").status_code == 201


def test_duplicate_pending_request_is_blocked(client, auth):
    assert _submit(client, auth).status_code == 201
    assert _submit(client, auth).status_code == 422


def test_manager_approval_provisions_access_and_audits(client, auth):
    req_id = _submit(client, auth, justification="New role").json()["id"]

    pending = client.get("/api/access-requests/pending-approvals", headers=auth(MARIA)).json()
    assert [r["id"] for r in pending] == [req_id]

    res = client.post(f"/api/access-requests/{req_id}/approve", json={"comment": "OK"}, headers=auth(MARIA))
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "provisioned"
    assert res.json()["granted_role"] == "viewer"

    grants = client.get("/api/employees/me/grants", headers=auth(EMMA)).json()
    assert [(g["application"]["slug"], g["role_name"]) for g in grants] == [("finance-reporting", "viewer")]

    actions = [log["action"] for log in client.get("/api/audit-logs", headers=auth(ALICE)).json()]
    for expected in ("access_request.created", "access_request.approved", "access.provisioned"):
        assert expected in actions

    # already has access -> a new identical request is not eligible
    assert _submit(client, auth).status_code == 422


def test_other_teams_manager_cannot_approve(client, auth):
    req_id = _submit(client, auth).json()["id"]
    assert client.get("/api/access-requests/pending-approvals", headers=auth(IVAN)).json() == []
    res = client.post(f"/api/access-requests/{req_id}/approve", json={}, headers=auth(IVAN))
    assert res.status_code == 403


def test_employee_cannot_approve_own_request(client, auth):
    req_id = _submit(client, auth).json()["id"]
    assert client.post(f"/api/access-requests/{req_id}/approve", json={}, headers=auth(EMMA)).status_code == 403


def test_admin_can_approve_with_lower_role_but_not_higher(client, auth):
    req_id = _submit(client, auth, requested_role="analyst", justification="FP&A").json()["id"]
    too_high = client.post(f"/api/access-requests/{req_id}/approve", json={"granted_role": "admin"}, headers=auth(ALICE))
    assert too_high.status_code == 422
    res = client.post(f"/api/access-requests/{req_id}/approve", json={"granted_role": "viewer"}, headers=auth(ALICE))
    assert res.status_code == 200 and res.json()["granted_role"] == "viewer"


def test_reject_and_no_double_decision(client, auth):
    req_id = _submit(client, auth).json()["id"]
    res = client.post(f"/api/access-requests/{req_id}/reject", json={"comment": "Not needed"}, headers=auth(MARIA))
    assert res.json()["status"] == "rejected"
    again = client.post(f"/api/access-requests/{req_id}/approve", json={}, headers=auth(MARIA))
    assert again.status_code == 409
    assert client.get("/api/employees/me/grants", headers=auth(EMMA)).json() == []


def test_request_visibility(client, auth):
    req_id = _submit(client, auth).json()["id"]
    assert client.get(f"/api/access-requests/{req_id}", headers=auth(EMMA)).status_code == 200
    assert client.get(f"/api/access-requests/{req_id}", headers=auth(MARIA)).status_code == 200
    assert client.get(f"/api/access-requests/{req_id}", headers=auth(JOHN)).status_code == 403
    assert client.get("/api/access-requests?scope=all", headers=auth(EMMA)).status_code == 403
    assert len(client.get("/api/access-requests?scope=team", headers=auth(MARIA)).json()) == 1
