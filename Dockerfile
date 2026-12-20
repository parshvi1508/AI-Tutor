FROM python:3.11-slim

WORKDIR /app

# Single-worker, single-process-pool instance (see ADR notes): Whisper, Kokoro
# and any locally-run ONNX models are duplicated per process, not per thread.
# Keep process count at 1 until the instance is sized for more; OMP/TOKENIZERS
# pins stop BLAS/tokenizer libs from spawning their own thread pools on top.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false \
    MALLOC_ARENA_MAX=2 \
    HF_HOME=/opt/models/hf \
    KOKORO_MODEL_DIR=/opt/models/kokoro \
    TIKTOKEN_CACHE_DIR=/opt/models/tiktoken

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 curl ghostscript \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Otherwise the first question after every restart downloads this vocabulary.
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"

COPY src/__init__.py src/__init__.py
COPY src/voice/download_models.py src/voice/download_models.py
# Render passes service env vars as build args, so this bakes the model in use.
ARG WHISPER_MODEL=base
# Bake the voice models in: otherwise the first spoken question after every
# deploy waits on ~270MB of downloads.
RUN python src/voice/download_models.py

COPY src/ src/

EXPOSE 8000

# Render injects PORT; 8000 is the local/docker-compose default.
CMD ["sh", "-c", "exec gunicorn -w 1 -k uvicorn.workers.UvicornWorker --timeout 600 --graceful-timeout 30 --bind 0.0.0.0:${PORT:-8000} src.api.routes:app"]
