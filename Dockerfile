FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/salespilot

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .
RUN groupadd --system salespilot \
    && useradd --system --gid salespilot --create-home salespilot \
    && chown -R salespilot:salespilot /app

USER salespilot

HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --retries=3 CMD ["python", "scripts/healthcheck.py"]

CMD ["python", "main.py"]
