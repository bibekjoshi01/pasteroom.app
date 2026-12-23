# PasteRoom API. Built and run by deploy/compose.yaml.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Never run as root. Uploads live on a volume mounted at /data/uploads.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin pasteroom \
    && mkdir -p /data/uploads && chown pasteroom /data/uploads
USER pasteroom

ENV STORAGE_DIR=/data/uploads
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# Published on the server's 127.0.0.1 only, so just nginx (on the same machine)
# can reach it, and trusting its X-Forwarded-For is safe: rate limits see each
# visitor's real IP.
# Several workers share rate limits and live updates through Redis.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${API_WORKERS:-2} --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 30 --no-server-header"]
