"""Database connection for the backend.

The backend owns its own Postgres database (users, sessions, meetings and generated
outputs); the Knowledge Assistant Service keeps its embeddings in a separate one.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings

DATABASE_URL = settings.database_url

# pool_pre_ping tests each pooled connection before use, so a Postgres restart
# costs one reconnect instead of a failed request
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session():
    """FastAPI dependency: one session per request, always closed afterwards."""
    with SessionLocal() as session:
        yield session
