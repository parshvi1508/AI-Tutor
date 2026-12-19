FROM python:3.11-slim

WORKDIR /app

# Single-worker, single-process-pool instance (see ADR notes): Surya/Whisper/
# Kokoro/sentence-transformers are each ~hundreds of MB and are not duplicated
# per OS thread, only per process. Keep process count at 1 until the instance
# is sized for more; OMP/TOKENIZERS pins stop BLAS/tokenizer libs from
# spawning their own thread pools on top of that.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 curl ghostscript \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/

RUN pip install --no-cache-dir gunicorn

EXPOSE 8000

CMD ["gunicorn", \
     "-w", "1", \
     "-k", "uvicorn.workers.UvicornWorker", \
     "--timeout", "120", \
     "--graceful-timeout", "30", \
     "--bind", "0.0.0.0:8000", \
     "src.api.routes:app"]
