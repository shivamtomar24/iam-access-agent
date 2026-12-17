"""Demo data: a small company with three teams, six applications and their access policies.

Run manually with:  python -m app.seed
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AccessPolicy, Application, AppRole, Employee
from app.security import hash_password

DEMO_PASSWORD = "Password123!"

APPLICATIONS = [
    {
        "slug": "finance-reporting", "name": "Finance Reporting", "owner_department": "Finance", "sensitivity": "high",
        "description": "Monthly P&L, budget vs. actuals and management reporting dashboards.",
        "aliases": ["finance reporting", "financial reporting", "finance reports", "finance dashboard", "reporting application"],
        "roles": [("viewer", "Read dashboards and export reports", 1),
                  ("analyst", "Build and edit reports, run ad-hoc queries", 2),
                  ("admin", "Manage data sources, users and permissions", 3)],
        "policies": [("Finance", ["viewer", "analyst"], "viewer", "Analyst role for controllers and FP&A only."),
                     ("IT Security", ["viewer", "analyst", "admin"], "viewer", "")],
    },
    {
        "slug": "sales-crm", "name": "Sales CRM", "owner_department": "Sales", "sensitivity": "medium",
        "description": "Customer accounts, opportunities and pipeline management.",
        "aliases": ["crm", "customer relationship", "sales pipeline", "customer database"],
        "roles": [("read_only", "View accounts and opportunities", 1),
                  ("sales_rep", "Manage own accounts and opportunities", 2),
                  ("crm_admin", "Configure CRM, manage users", 3)],
        "policies": [("Sales", ["read_only", "sales_rep"], "sales_rep", ""),
                     ("Finance", ["read_only"], "read_only", "Finance may view deal values for forecasting."),
                     ("IT Security", ["read_only", "crm_admin"], "read_only", "")],
    },
    {
        "slug": "hr-portal", "name": "HR Portal", "owner_department": "HR", "sensitivity": "high",
        "description": "Leave requests, personal data and employee records.",
        "aliases": ["hr", "human resources", "leave", "vacation", "employee records"],
        "roles": [("self_service", "Manage own profile and leave", 1),
                  ("hr_specialist", "View and edit employee records", 2),
                  ("hr_admin", "Full administration", 3)],
        "policies": [("*", ["self_service"], "self_service", "Every employee gets self-service."),
                     ("HR", ["self_service", "hr_specialist"], "hr_specialist", "")],
    },
    {
        "slug": "code-repository", "name": "Code Repository", "owner_department": "Engineering", "sensitivity": "medium",
        "description": "Git hosting for all source code, pull requests and CI pipelines.",
        "aliases": ["git", "repository", "repo", "source code", "code"],
        "roles": [("reader", "Clone and read repositories", 1),
                  ("developer", "Push branches and open pull requests", 2),
                  ("maintainer", "Merge to protected branches, manage settings", 3)],
        "policies": [("Engineering", ["reader", "developer", "maintainer"], "developer",
                      "Maintainer requires tech-lead justification."),
                     ("IT Security", ["reader"], "reader", "")],
    },
    {
        "slug": "cloud-console", "name": "Cloud Console", "owner_department": "Engineering", "sensitivity": "high",
        "description": "Production cloud infrastructure (compute, storage, networking).",
        "aliases": ["cloud", "aws", "azure", "infrastructure", "production servers"],
        "roles": [("viewer", "Read-only access to resources and logs", 1),
                  ("operator", "Deploy and restart services", 2),
                  ("owner", "Full control including IAM and billing", 3)],
        "policies": [("Engineering", ["viewer", "operator"], "viewer", ""),
                     ("IT Security", ["viewer", "operator", "owner"], "viewer", "")],
    },
    {
        "slug": "payroll", "name": "Payroll System", "owner_department": "HR", "sensitivity": "high",
        "description": "Salary processing and payslips.",
        "aliases": ["payroll", "salary", "payslip", "payslips"],
        "roles": [("viewer", "View payroll runs", 1),
                  ("processor", "Prepare and run payroll", 2),
                  ("admin", "Configure payroll", 3)],
        "policies": [("Finance", ["viewer"], "viewer", ""),
                     ("HR", ["viewer", "processor"], "viewer", "")],
    },
]

# (email, full name, department, title, system role, manager email)
EMPLOYEES = [
    ("alice.admin@acme.test", "Alice Admin", "IT Security", "IAM Administrator", "admin", None),
    ("maria.manager@acme.test", "Maria Manager", "Finance", "Head of Finance", "manager", None),
    ("ivan.lead@acme.test", "Ivan Lead", "Engineering", "Engineering Manager", "manager", None),
    ("sam.lead@acme.test", "Sam Lead", "Sales", "Sales Director", "manager", None),
    ("emma.employee@acme.test", "Emma Employee", "Finance", "Financial Analyst", "employee", "maria.manager@acme.test"),
    ("john.dev@acme.test", "John Developer", "Engineering", "Software Engineer", "employee", "ivan.lead@acme.test"),
    ("sara.sales@acme.test", "Sara Sales", "Sales", "Account Executive", "employee", "sam.lead@acme.test"),
]


def seed_demo_data(db: Session) -> None:
    pw = hash_password(DEMO_PASSWORD)
    by_email: dict[str, Employee] = {}
    for email, name, dept, title, role, manager in EMPLOYEES:
        emp = Employee(email=email, full_name=name, department=dept, job_title=title, system_role=role,
                       hashed_password=pw, manager=by_email.get(manager) if manager else None)
        db.add(emp)
        by_email[email] = emp

    for spec in APPLICATIONS:
        app = Application(
            slug=spec["slug"], name=spec["name"], description=spec["description"],
            owner_department=spec["owner_department"], sensitivity=spec["sensitivity"], aliases=spec["aliases"],
            roles=[AppRole(name=n, description=d, privilege_level=lvl) for n, d, lvl in spec["roles"]],
        )
        app.policies = [AccessPolicy(department=dept, allowed_roles=allowed, default_role=default, notes=notes)
                        for dept, allowed, default, notes in spec["policies"]]
        db.add(app)
    db.commit()


def seed_if_empty(db: Session) -> bool:
    if db.scalars(select(Employee).limit(1)).first() is not None:
        return False
    seed_demo_data(db)
    return True


if __name__ == "__main__":
    from app.database import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        print("Seeded demo data" if seed_if_empty(session) else "Database already contains data")
