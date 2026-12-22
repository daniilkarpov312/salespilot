FROM python:3.15-slim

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

CMD ["python", "main.py"]
