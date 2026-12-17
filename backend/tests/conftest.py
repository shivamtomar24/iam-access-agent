import os

# Configure the app for tests *before* it is imported.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ["OPENAI_API_KEY"] = ""
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["BCRYPT_ROUNDS"] = "4"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Employee  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_demo_data  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    seed_demo_data(session)
    yield session
    session.close()


@pytest.fixture
def client(db):
    return TestClient(app)


@pytest.fixture
def auth(client):
    """auth('emma.employee@acme.test') -> Authorization header for that demo user."""
    cache: dict[str, dict] = {}

    def _headers(email: str) -> dict:
        if email not in cache:
            res = client.post("/api/auth/token", data={"username": email, "password": DEMO_PASSWORD})
            assert res.status_code == 200, res.text
            cache[email] = {"Authorization": f"Bearer {res.json()['access_token']}"}
        return cache[email]

    return _headers


@pytest.fixture
def employee(db):
    return lambda email: db.scalars(select(Employee).where(Employee.email == email)).one()


EMMA = "emma.employee@acme.test"        # Finance employee, manager = Maria
MARIA = "maria.manager@acme.test"       # Finance manager
IVAN = "ivan.lead@acme.test"            # Engineering manager (not Emma's manager)
JOHN = "john.dev@acme.test"             # Engineering employee
ALICE = "alice.admin@acme.test"         # IAM admin
