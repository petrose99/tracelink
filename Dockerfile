# Tracelink on Relate, one command, no key, no Node:
#   docker build -t tracelink .
#   docker run --rm -p 127.0.0.1:8000:8000 tracelink        # then open http://localhost:8000
# It serves the committed front-end (web/dist) on the demo world (data/demo.rl). Without a model key the agent runs
# offline from the checks; pass -e LLM_API_KEY=... (and LLM_BASE_URL, LLM_MODEL) to use your own model.
# Case copies live inside the container and are gone when it stops. With the office graph server (Neo4j) as well:
# `docker compose up` (docker-compose.yml builds this image and runs it beside Neo4j).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Relate keeps a lock file beside the store even when it opens it read-only, so data/ and cases/ are the user's.
RUN useradd --create-home tracelink && mkdir -p cases && chown -R tracelink /app/cases /app/data
USER tracelink
EXPOSE 8000
# 0.0.0.0 inside the container only; publish it on 127.0.0.1. "localhost" is allowed on any port so -p 8080:8000 works.
CMD ["python", "server.py", "--bind", "0.0.0.0", "--office", "off", "--allow-host", "localhost", "--allow-host", "127.0.0.1"]
