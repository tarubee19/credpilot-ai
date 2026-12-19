FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# Needed by the OCR engine's image library.
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY backend ./backend
# Editable install keeps the project root (migrations, evaluation results) resolvable.
RUN pip install -e ".[llm,local-models,ocr]"
COPY alembic.ini ./
COPY migrations ./migrations
COPY evaluation ./evaluation
COPY docker/entrypoint.sh /entrypoint.sh
RUN useradd --create-home app && mkdir -p /app/var && chown app /app/var && chmod +x /entrypoint.sh
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health/ready')"
ENTRYPOINT ["/entrypoint.sh"]
