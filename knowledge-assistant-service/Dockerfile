# Knowledge Assistant Service image.
# Build and start it from the repo root:   docker compose up -d --build kas

# a small official image with Python 3.13, the version the service is developed on
FROM python:3.13-slim

# every path below is relative to this folder inside the image
WORKDIR /app

# torch first, from the CPU-only index. The default Linux build bundles NVIDIA's CUDA
# libraries and is several GB larger, and this image has to run on laptops with no GPU.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# dependencies before the code. Docker caches each step and reruns a step only when what
# it copies has changed, so editing src/ does not reinstall every package.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY src src

# where the BGE-M3 model (2.3 GB) is downloaded on the first start. docker-compose.yml
# mounts a volume here, so it is downloaded once and survives rebuilding the image.
ENV HF_HOME=/models

# documents the port; publishing it to the host is done in docker-compose.yml
EXPOSE 8002

# bring the database tables up to date, then serve. 0.0.0.0 means "listen on every network
# interface": with 127.0.0.1 the service would only be reachable from inside the container.
# "exec" replaces the shell with uvicorn, so "docker compose stop" reaches uvicorn directly
# and it shuts down cleanly instead of being killed after a 10 second wait.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn src.main:app --host 0.0.0.0 --port 8002"]
