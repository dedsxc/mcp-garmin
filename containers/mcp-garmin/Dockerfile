FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/home/garmin \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8000 \
    MCP_DOWNLOAD_DIR=/data/activities

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN pip install --no-cache-dir . \
    && useradd --create-home --home-dir /home/garmin --uid 10001 garmin \
    && install -d -o garmin -g garmin -m 0700 /home/garmin/.garminconnect /data/activities

USER 10001:10001
WORKDIR /home/garmin

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"MCP_PORT\", \"8000\")}/healthz', timeout=3)"]

CMD ["mcp-garmin-http"]
