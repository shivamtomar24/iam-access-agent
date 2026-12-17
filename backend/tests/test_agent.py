import json
from types import SimpleNamespace

from app.agent.agent import run_agent
from tests.conftest import ALICE, EMMA, JOHN

EXAMPLE = "I need access to the finance reporting application because I am joining the finance team."


def test_rule_based_agent_handles_example_request(client, auth):
    res = client.post("/api/agent/chat", json={"message": EXAMPLE}, headers=auth(EMMA))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "rule-based"
    assert body["decision"]["application"] == "finance-reporting"
    assert body["decision"]["recommended_role"] == "viewer"
    assert body["access_request"]["status"] == "pending"
    assert body["access_request"]["created_via"] == "agent"
    assert [t["name"] for t in body["tool_calls"]] == [
        "get_requester_profile", "search_applications", "get_access_policy", "recommend_role", "submit_access_request",
    ]
    assert "Maria Manager" in body["reply"]
    assert body["access_request"]["requested_role"] is None  # Emma never named a role

    actions = [log["action"] for log in client.get("/api/audit-logs", headers=auth(ALICE)).json()]
    assert "agent.request_interpreted" in actions


def test_agent_detects_requested_permission_level(client, auth):
    msg = "I need write access to the code repository to push my feature branches"
    body = client.post("/api/agent/chat", json={"message": msg}, headers=auth(JOHN)).json()
    assert body["decision"]["requested_role"] == "developer"
    assert body["access_request"]["recommended_role"] == "developer"


def test_agent_explains_ineligible_request(client, auth):
    body = client.post("/api/agent/chat", json={"message": "Give me payroll access"}, headers=auth(JOHN)).json()
    assert body["decision"]["eligible"] is False
    assert body["access_request"] is None
    assert "can't submit" in body["reply"]


def test_agent_asks_for_clarification(client, auth):
    body = client.post("/api/agent/chat", json={"message": "I need access please"}, headers=auth(EMMA)).json()
    assert body["access_request"] is None
    assert "Finance Reporting" in body["reply"]


# ---------- OpenAI tool-calling loop with a fake client (no network) ----------
def _tool_call(i, name, args):
    return SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


class FakeOpenAI:
    """Replays a scripted conversation the way the real chat.completions API would."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, str):
            message = SimpleNamespace(content=step, tool_calls=None)
        else:
            message = SimpleNamespace(content=None, tool_calls=[_tool_call(i, n, a) for i, (n, a) in enumerate(step)])
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_openai_agent_tool_calling_loop(db, employee):
    fake = FakeOpenAI([
        [("get_requester_profile", {}), ("search_applications", {"query": "finance reporting"})],
        [("recommend_role", {"application_slug": "finance-reporting", "requested_role": None})],
        [("submit_access_request", {"application_slug": "finance-reporting", "role": "viewer",
                                    "justification": "Joining the finance team",
                                    "explanation": "Viewer is the Finance default."})],
        "I've requested viewer access to Finance Reporting; Maria Manager will review it.",
    ])
    result = run_agent(db, employee(EMMA), EXAMPLE, [], client=fake)

    assert result.mode == "openai"
    assert result.ctx.created_request.recommended_role == "viewer"
    assert result.ctx.created_request.ai_explanation == "Viewer is the Finance default."
    assert len(fake.calls) == 4
    assert fake.calls[0]["tools"]  # tool schemas were sent
    assert fake.calls[-1]["messages"][-1]["role"] == "tool"


def test_llm_cannot_escalate_privileges(db, employee):
    fake = FakeOpenAI([
        [("submit_access_request", {"application_slug": "finance-reporting", "role": "admin", "justification": "pls"})],
        "Done.",
    ])
    result = run_agent(db, employee(EMMA), "make me finance admin", [], client=fake)
    # policy engine re-evaluates server-side and downgrades to the highest *allowed* role
    assert result.ctx.created_request.recommended_role == "analyst"


def test_openai_failure_falls_back_to_rule_based(db, employee):
    class Broken:
        chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_: (_ for _ in ()).throw(RuntimeError("down"))))

    result = run_agent(db, employee(EMMA), EXAMPLE, [], client=Broken())
    assert result.mode == "rule-based"
    assert result.ctx.created_request is not None
