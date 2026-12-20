FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false \
    MALLOC_ARENA_MAX=2 \
    KOKORO_MODEL_DIR=/opt/models/kokoro

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY tts_service/requirements.txt ./tts_service/requirements.txt
RUN pip install --no-cache-dir -r tts_service/requirements.txt

# Need src.voice.download_models and src.models.voice for model download
COPY src/__init__.py src/__init__.py
COPY src/voice/__init__.py src/voice/__init__.py
COPY src/voice/download_models.py src/voice/download_models.py
COPY src/models/__init__.py src/models/__init__.py
COPY src/models/voice.py src/models/voice.py
COPY tts_service/ tts_service/

# Bake Kokoro models in so cold start doesn't download ~270MB
RUN python -c "from src.voice.download_models import kokoro_files; from pathlib import Path; kokoro_files(Path('/opt/models/kokoro'))"

EXPOSE 8003

CMD ["sh", "-c", "exec gunicorn -w 1 -k uvicorn.workers.UvicornWorker --timeout 120 --graceful-timeout 30 --bind 0.0.0.0:${PORT:-8003} tts_service.app:app"]
