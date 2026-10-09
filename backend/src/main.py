"""Backend API: the only service the browser talks to.

It authenticates users, stores uploads and results, and orchestrates the AI Processing
Service and the Knowledge Assistant Service. Routes live in src/routers/.

GET /        liveness
GET /health  database and downstream service status
"""

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .clients import AIProcessingClient, KnowledgeAssistantClient, get_ai_client, get_kas_client
from .config import settings
from .db import SessionLocal
from .deps import DbSession
from .processing import fail_interrupted
from .routers import auth, chat, meetings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        with SessionLocal() as session:
            interrupted = fail_interrupted(session)
        if interrupted:
            logger.warning("marked %d interrupted meeting(s) as failed", interrupted)
    except SQLAlchemyError:
        # start anyway: /health reports the database as down and requests fail clearly
        logger.error("database unavailable at startup; is backend-db running and migrated?")
    yield


app = FastAPI(
    title="Backend API",
    description="Backend API for the Meeting Intelligence Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,  # the refresh token travels in a cookie
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(meetings.router)
app.include_router(chat.router)


@app.get("/")
def root():
    return {
        "message": "Backend is running"
    }


@app.get("/health")
def health(
    response: Response,
    session: DbSession,
    ai: Annotated[AIProcessingClient, Depends(get_ai_client)],
    kas: Annotated[KnowledgeAssistantClient, Depends(get_kas_client)],
):
    """503 when the backend's own database is down; a downstream service being down
    only shows as "degraded", since sign-in and reading stored meetings still work."""
    try:
        session.execute(text("SELECT 1"))
        database = True
    except SQLAlchemyError:
        database = False
    services = {
        "database": database,
        "ai_processing_service": ai.is_up(),
        "knowledge_assistant_service": kas.is_up(),
    }
    if not database:
        response.status_code = 503
        status = "unavailable"
    else:
        status = "ok" if all(services.values()) else "degraded"
    return {"status": status, "services": {k: "up" if v else "down" for k, v in services.items()}}
