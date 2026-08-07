FROM python:3.12.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MEMORY_DB_PATH=/data/memories.db

WORKDIR /app

COPY pyproject.toml requirements.lock README.md ./
COPY app ./app
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.lock \
    && python -m pip install --no-cache-dir --disable-pip-version-check --no-deps .

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
