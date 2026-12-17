# hapax-defs: stateless. The catalog is vendored data baked into the image.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    HAPAX_DEFS_DATA=/app/data
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md /app/
COPY src/ /app/src/
RUN pip install /app
COPY data/ /app/data/
RUN useradd -m -u 10001 appuser
USER appuser
EXPOSE 8075
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8075/healthz || exit 1
CMD ["uvicorn", "--factory", "hapax_defs.api:app_from_env", "--host", "0.0.0.0", "--port", "8075", "--proxy-headers"]
