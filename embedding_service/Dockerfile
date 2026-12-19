FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false \
    MALLOC_ARENA_MAX=2 \
    HF_HOME=/opt/models

COPY embedding_service/requirements.txt ./embedding_service/requirements.txt
RUN pip install --no-cache-dir -r embedding_service/requirements.txt

# Only the torch-free model module is shared with the main app.
COPY src/__init__.py src/__init__.py
COPY src/indexing/__init__.py src/indexing/onnx_backend.py src/indexing/
COPY embedding_service/ embedding_service/

# Bake the models in, so a cold start never waits on a download.
RUN python -c "from embedding_service.app import embedding_model, cross_encoder; embedding_model.load(); cross_encoder.load()"
ENV HF_HUB_OFFLINE=1

EXPOSE 8002

# Render injects PORT (10000) and routes private traffic to it.
CMD ["sh", "-c", "exec gunicorn -w 1 -k uvicorn.workers.UvicornWorker --timeout 120 --graceful-timeout 30 --bind 0.0.0.0:${PORT:-8002} embedding_service.app:app"]
