"""Database connection for the Knowledge Assistant Service.

The URL comes from KAS_DATABASE_URL. The default matches the kas-db container in
docker-compose.yml as seen from the host machine; inside Compose the host is kas-db.
"""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get(
    "KAS_DATABASE_URL", "postgresql+psycopg://kas:kas_dev_password@localhost:5432/kas"
)

# pool_pre_ping tests each pooled connection before use, so a Postgres restart
# costs one reconnect instead of a failed request
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session():
    """FastAPI dependency: one session per request, always closed afterwards."""
    with SessionLocal() as session:
        yield session
