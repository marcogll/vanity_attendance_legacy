# ── Imagen base ──────────────────────────────────────────────────
FROM python:3.11-slim

# Metadatos
LABEL maintainer="Vanity V Carranza" \
      description="Bot de certificación de asistencia — Telegram + Webhook + Email"

# Variables de entorno para Python
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Mexico_City

# ── Dependencias del sistema ──────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

# ── Directorio de trabajo ─────────────────────────────────────────
WORKDIR /app

# ── Dependencias Python ───────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Código fuente ─────────────────────────────────────────────────
COPY . .

# ── Carpetas de runtime (se sobreescriben con volúmenes en compose) ─
RUN mkdir -p /app/incoming /app/data

# ── Entrypoint ────────────────────────────────────────────────────
CMD ["python", "main.py"]
