FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    TOKENIZERS_PARALLELISM=false

COPY embedding_service/requirements.txt ./embedding_service/requirements.txt
RUN pip install --no-cache-dir -r embedding_service/requirements.txt

COPY embedding_service/ embedding_service/

EXPOSE 8002

CMD ["gunicorn", \
     "-w", "1", \
     "-k", "uvicorn.workers.UvicornWorker", \
     "--timeout", "120", \
     "--graceful-timeout", "30", \
     "--bind", "0.0.0.0:8002", \
     "embedding_service.app:app"]
