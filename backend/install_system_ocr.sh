#!/usr/bin/env bash
set -euo pipefail

# Installs system-level Arabic OCR dependencies (Tesseract executable, Arabic language data 'ara',
# Poppler pdftoppm, Amiri Arabic font, libraqm complex text shaping, and PaddleOCR shared libraries).
apt-get update
apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    tesseract-ocr \
    tesseract-ocr-ara \
    poppler-utils \
    fonts-hosny-amiri \
    libraqm0 \
    libgl1 \
    libglib2.0-0 \
    libgomp1

tesseract --version
tesseract --list-langs | grep -q "ara"
echo "Tesseract Arabic OCR ('ara') and Poppler ('pdftoppm') verified."
