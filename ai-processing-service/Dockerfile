# AI Processing Service image.
# Build and start it from the repo root:   docker compose up -d --build ai

FROM python:3.13-slim

WORKDIR /app

# dependencies before the code, so editing src/ does not reinstall every package
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src src

EXPOSE 8001

# GEMINI_API_KEY and GEMINI_MODEL come from docker-compose.yml. "exec" lets
# "docker compose stop" reach uvicorn directly.
CMD ["sh", "-c", "exec uvicorn src.main:app --host 0.0.0.0 --port 8001"]
