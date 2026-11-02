# THROWAWAY: one-shot probe service for Railway (or any host). Not production code.
# Build context is the repo root. On Railway set RAILWAY_DOCKERFILE_PATH=spike/Dockerfile.
# Variable PROBES picks what runs (default: rekrute). See spike/railway_entry.sh.
FROM python:3.12-slim
WORKDIR /app
COPY spike/requirements.txt spike/requirements.txt
RUN pip install --no-cache-dir -r spike/requirements.txt
COPY spike spike
CMD ["sh", "spike/railway_entry.sh"]
