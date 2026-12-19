FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 ghostscript \
    && rm -rf /var/lib/apt/lists/*

COPY ocr_service/requirements.txt ./ocr_service/requirements.txt
RUN pip install --no-cache-dir -r ocr_service/requirements.txt

# Only the OCR-side of src/ is needed here (src.models.document, src.ocr.*);
# the rest of src/ (db, indexing, retrieval, tutor, voice, api) is never
# imported by ocr_service/app.py, so it's harmless that it's present but
# unused -- copying it as a unit keeps this Dockerfile simple and avoids the
# two services' OCR code drifting apart.
COPY src/ src/
COPY ocr_service/ ocr_service/

EXPOSE 8001

# Render injects PORT (10000) and routes private traffic to it.
CMD ["sh", "-c", "exec gunicorn -w 1 -k uvicorn.workers.UvicornWorker --timeout 600 --graceful-timeout 30 --bind 0.0.0.0:${PORT:-8001} ocr_service.app:app"]
