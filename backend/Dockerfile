# Backend API image.
# Build and start it from the repo root:   docker compose up -d --build backend

FROM python:3.13-slim

WORKDIR /app

# dependencies before the code, so editing src/ does not reinstall every package
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY src src

# uploaded transcripts are kept here; docker-compose.yml mounts a volume on it
RUN mkdir -p /app/storage

EXPOSE 8000

# bring the database tables up to date, then serve. 0.0.0.0 = listen on every network
# interface, so the published port reaches it. "exec" lets "docker compose stop" reach
# uvicorn directly instead of waiting out Docker's 10 second kill timer.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn src.main:app --host 0.0.0.0 --port 8000"]
