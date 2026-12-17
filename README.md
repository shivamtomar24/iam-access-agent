# AI-Powered IAM Access Management Agent

![CI](https://github.com/shivamtomar24/iam-access-agent/actions/workflows/ci.yml/badge.svg)

**Python · FastAPI · React · TypeScript · PostgreSQL · OpenAI tool calling · RBAC · JWT · Docker**

A full-stack assistant that lets employees request access to internal applications in plain language. An LLM agent
interprets the request, checks the company's access policies, recommends the **least-privileged** role and submits the
request for **manager approval**. After approval, access is provisioned (simulated), and every step goes into an
**audit log**.

> *"I need access to the finance reporting application because I am joining the finance team."*
>
> → Agent identifies **Finance Reporting**, sees the requester is in **Finance**, recommends **viewer** (not analyst or
> admin), submits request #1 to **Maria Manager** → Maria approves → account provisioned → all of it audited.

![Assistant](docs/screenshots/03-assistant-request.png)

---

## Features

| Area | What it does |
|---|---|
| **AI agent** | OpenAI function calling with 5 tools (`get_requester_profile`, `search_applications`, `get_access_policy`, `recommend_role`, `submit_access_request`). Runs a multi-step tool loop and explains its decision. |
| **Offline mode** | If `OPENAI_API_KEY` is not set (or the API fails), a deterministic rule-based agent uses the **same tools**, so the app, demo and tests work without a key. |
| **Policy engine** | Per-department policies (with `*` fallback) define allowed roles and a default role. Requests are downgraded to the highest permitted role; elevated roles need a justification; existing access is detected. |
| **Guardrails** | Tools run with the authenticated user's identity, and the policy engine re-checks every submission on the server, so the LLM cannot raise privileges (covered by a test). |
| **Approval workflow** | Only the requester's manager (or an IAM admin) can decide. Nobody can approve their own request. An approver may grant a *lower* role, never a higher one. |
| **Provisioning** | A simulated connector creates the grant and an external account id, and supersedes older grants. Built so it can be swapped for SCIM or a real admin API. |
| **Audit log** | Logins (including failed ones), agent interpretations (message, tools called, outcome), request creation, decisions, provisioning and policy changes. |
| **Auth & RBAC** | OAuth 2.0 password flow issuing JWT bearer tokens; `employee` / `manager` / `admin` roles enforced by FastAPI dependencies. |
| **Dashboard** | React + TypeScript: chat assistant with decision card and agent trace, My Access, Approvals, Audit Log, Application catalog. |

## Architecture

```mermaid
flowchart LR
    U[Employee / Manager] -->|React SPA| FE[Frontend<br/>React + TS + Vite<br/>nginx]
    FE -->|/api + JWT| API[FastAPI backend]
    API --> AUTH[Auth & RBAC<br/>OAuth2 / JWT]
    API --> AG[AI agent<br/>tool-calling loop]
    AG -->|chat.completions + tools| OAI[(OpenAI API)]
    AG --> TOOLS[Agent tools]
    TOOLS --> POL[Policy engine<br/>least privilege]
    TOOLS --> WF[Request workflow]
    WF --> PROV[Provisioning connector<br/>simulated]
    WF --> AUD[Audit log]
    POL & WF & PROV & AUD --> DB[(PostgreSQL<br/>SQLAlchemy 2.0)]
```

**Request lifecycle:** `pending → approved → provisioned`, or `pending → rejected`

## Quick start (Docker)

```bash
cp .env.example .env          # optionally set OPENAI_API_KEY
docker compose up --build
```

| Service | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| PostgreSQL | localhost:5432 (iam / iam) |

The database is created and seeded with demo data on first start.

### Demo accounts (password `Password123!`)

| User | Department | Role | Notes |
|---|---|---|---|
| emma.employee@acme.test | Finance | employee | Reports to Maria |
| john.dev@acme.test | Engineering | employee | Reports to Ivan |
| sara.sales@acme.test | Sales | employee | Reports to Sam |
| maria.manager@acme.test | Finance | manager | Approves Emma's requests |
| ivan.lead@acme.test / sam.lead@acme.test | Eng / Sales | manager | |
| alice.admin@acme.test | IT Security | admin | Sees everything, can approve anything |

**Try it:** log in as Emma → use the example prompt → log in as Maria → *Approvals* → approve → log in as Alice →
*Audit Log*. Also try John asking for "payroll access" (denied by policy) or Emma asking for Finance Reporting
"admin" (downgraded to analyst, justification required).

## Local development

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
(cd .. && docker compose up -d db)        # or any local PostgreSQL
export DATABASE_URL=postgresql+psycopg://iam:iam@localhost:5432/iam
uvicorn app.main:app --reload              # http://localhost:8000/docs

# Frontend (proxies /api to :8000)
cd frontend
npm install
npm run dev                                # http://localhost:5173
```

## Testing

```bash
cd backend
pytest                    # 31 tests, in-memory SQLite, no API key needed
TEST_DATABASE_URL=postgresql+psycopg://iam:iam@localhost:5432/iam_test pytest   # against PostgreSQL
ruff check .
```

The tests cover authentication and RBAC, every policy-engine rule, the full approval and provisioning workflow
(including segregation of duties, double decisions and duplicate requests), the rule-based agent, and the **OpenAI
tool-calling loop using a scripted fake client** (including a privilege-escalation attempt and fallback when the API
is down).

CI (GitHub Actions) runs lint + tests against a PostgreSQL service container, type-checks and builds the frontend,
then builds the Docker images.

## API overview

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/auth/token` | public (OAuth2 password form) |
| GET | `/api/auth/me` | any user |
| POST | `/api/agent/chat` | any user: natural-language request |
| GET | `/api/applications`, `/api/applications/{slug}` | any user |
| POST | `/api/applications` | admin |
| GET / PUT | `/api/applications/{slug}/policies` | any user / admin |
| POST | `/api/policy/evaluate` | any user: dry-run the policy engine |
| POST | `/api/access-requests` | any user: form-based request |
| GET | `/api/access-requests?scope=mine\|team\|all` | user / manager / admin |
| GET | `/api/access-requests/pending-approvals` | manager, admin |
| POST | `/api/access-requests/{id}/approve` \| `/reject` | requester's manager, admin |
| GET | `/api/employees`, `/api/employees/me/grants` | manager+ / any user |
| POST | `/api/employees` | admin |
| GET | `/api/audit-logs?action=&actor=` | manager, admin |

## Policy model

```
Application ──< AppRole (name, privilege_level)
     └──────< AccessPolicy (department | "*", allowed_roles[], default_role)
```

| Situation | Result |
|---|---|
| No role requested | the department's `default_role` |
| Requested role allowed, ≤ default | granted as requested |
| Requested role allowed, > default | allowed, **justification required** |
| Requested role not allowed | downgraded to the highest allowed role below it |
| No policy for the department | not eligible: explain and point to the app owner |
| Already holds equal/higher role | not eligible: no new access needed |

## Project structure

```
backend/
  app/
    agent/        agent.py (OpenAI loop + rule-based fallback), tools.py (tools + JSON schemas)
    routers/      auth, employees, applications, access_requests, audit, agent
    services/     policy.py, requests.py (workflow), provisioning.py, audit.py
    models.py     SQLAlchemy models    schemas.py  Pydantic schemas
    security.py   bcrypt + JWT         deps.py     current user + RBAC guards
    seed.py       demo company, apps and policies
  tests/          pytest suite
frontend/
  src/pages/      Login, Assistant, MyAccess, Approvals, AuditLogPage, Catalog
docker-compose.yml   .github/workflows/ci.yml   docs/screenshots/
```

## Screenshots

| | |
|---|---|
| ![Login](docs/screenshots/01-login.png) | ![Assistant](docs/screenshots/02-assistant-empty.png) |
| ![Agent trace](docs/screenshots/08-agent-trace.png) | ![Approvals](docs/screenshots/04-approvals.png) |
| ![Audit log](docs/screenshots/05-audit-log.png) | ![My access](docs/screenshots/06-my-access.png) |

## Possible extensions

- Alembic migrations, plus SSO through an external OAuth/OIDC provider (Keycloak, Entra ID)
- Time-bound access with automatic expiry, and periodic access reviews for high-sensitivity apps
- Real SCIM provisioning connector, and email or Slack notifications to approvers
- Multi-stage approval (manager → application owner) for high-sensitivity roles
# iam-access-agent
# iam-access-agent
# iam-access-agent
