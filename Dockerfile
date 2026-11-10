# =============================================================================
# RawihGrading FastAPI Backend & Worker — Google Cloud Run Production Dockerfile (Root context)
# =============================================================================
FROM python:3.11-slim

# Prevent python from writing pyc files and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    ENVIRONMENT=production \
    PYTHONPATH=/app \
    RAWIH_OCR_LANG=ara \
    RAWIH_LOCAL_STORAGE_DIR=/tmp/rawih_local_storage

WORKDIR /app

# Install OS dependencies required by psycopg2, PyMuPDF, Poppler (pdftoppm),
# Tesseract Arabic OCR (tesseract-ocr + tesseract-ocr-ara), and PaddleOCR (libgl1, libgomp1)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    tesseract-ocr \
    tesseract-ocr-ara \
    poppler-utils \
    fonts-hosny-amiri \
    libraqm0 \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && tesseract --version \
    && tesseract --list-langs | grep -q "ara" \
    && rm -rf /var/lib/apt/lists/*

# Security: Create non-root system user and group
RUN groupadd -r rawih && useradd -r -g rawih -d /app -s /sbin/nologin rawih

# Install Python dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend source code and migrations
COPY backend /app/backend
COPY backend/alembic.ini /app/alembic.ini

# Ensure scratch directory, alembic symlink, and workspace are owned by non-root user
RUN ln -sf /app/backend/alembic /app/alembic && \
    mkdir -p /tmp/rawih_local_storage && \
    chown -R rawih:rawih /app /tmp/rawih_local_storage

USER rawih

# Cloud Run defaults to listening on port 8080 (or $PORT)
EXPOSE 8080

# Production Cloud Run entrypoint: dynamic PORT binding with uvicorn
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 2 --access-log"]
