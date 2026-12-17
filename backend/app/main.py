"""FastAPI application entrypoint."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import access_requests, agent, applications, audit, auth, employees
from app.seed import seed_if_empty

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    if settings.seed_demo_data:
        with SessionLocal() as db:
            if seed_if_empty(db):
                logging.getLogger(__name__).info("Seeded demo data")
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI-powered assistant for requesting, approving and provisioning access to internal applications.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth.router, employees.router, applications.router, access_requests.router, audit.router, agent.router):
    app.include_router(r)


@app.get("/api/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "agent_mode": "openai" if settings.openai_api_key else "rule-based"}
