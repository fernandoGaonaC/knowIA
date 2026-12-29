FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app

WORKDIR /app

# Dependencias del sistema: compilador para wheels sin binario y libgomp para onnxruntime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --home-dir /home/app --shell /bin/bash app

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt \
    && apt-get purge -y --auto-remove build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=app:app . .
# Normaliza finales de línea por si el checkout en Windows introduce CRLF.
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh \
    && chmod +x /app/docker-entrypoint.sh \
    && mkdir -p /app/data /app/logs \
    && chown -R app:app /app /home/app

USER app

# Pre-descarga el runtime de Copilot CLI si hay red; si falla, el SDK lo intenta al primer uso.
RUN python -m copilot download-runtime || true

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
