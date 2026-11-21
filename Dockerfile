# =============================================================================
# RawihGrading FastAPI Backend — Render Free-Tier & Cloud Run Dockerfile (Root context)
# =============================================================================
FROM python:3.11-slim

ARG INSTALL_OCR=false

# Prevent python from writing pyc files and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=10000 \
    ENVIRONMENT=production \
    PYTHONPATH=/app \
    RAWIH_OCR_LANG=ara \
    RAWIH_LOCAL_STORAGE_DIR=/tmp/rawih_local_storage

WORKDIR /app

# Install minimal runtime OS packages (and optional Arabic OCR packages only when INSTALL_OCR=true)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && if [ "$INSTALL_OCR" = "true" ]; then \
        apt-get install -y --no-install-recommends \
            tesseract-ocr \
            tesseract-ocr-ara \
            poppler-utils \
            fonts-hosny-amiri \
            libraqm0 \
            libgl1 \
            libglib2.0-0 \
            libgomp1 \
        && tesseract --version \
        && tesseract --list-langs | grep -q "ara"; \
    fi \
    && rm -rf /var/lib/apt/lists/*

# Security: Create non-root system user and group
RUN groupadd -r rawih && useradd -r -g rawih -d /app -s /sbin/nologin rawih

# Install Python dependencies (lite by default for 512 MB RAM safety; full OCR stack if INSTALL_OCR=true)
COPY backend/requirements-lite.txt /app/backend/requirements-lite.txt
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    if [ "$INSTALL_OCR" = "true" ]; then \
        pip install --no-cache-dir -r /app/backend/requirements.txt; \
    else \
        pip install --no-cache-dir -r /app/backend/requirements-lite.txt; \
    fi

# Copy backend source code and migrations
COPY backend /app/backend
COPY backend/alembic.ini /app/alembic.ini

# Ensure scratch directory, alembic symlink, and workspace are owned by non-root user
RUN ln -sf /app/backend/alembic /app/alembic && \
    mkdir -p /tmp/rawih_local_storage && \
    chown -R rawih:rawih /app /tmp/rawih_local_storage

USER rawih

# Render Free Tier listens on $PORT (default 10000)
EXPOSE 10000

# Production entrypoint: run Neon/PostgreSQL migrations idempotently, then start single-worker uvicorn
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --access-log"]
