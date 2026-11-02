# THROWAWAY: one-shot S12 probe for Railway (or any host). Not production code.
# Build context is the repo root. On Railway set the variable RAILWAY_DOCKERFILE_PATH=spike/Dockerfile.
FROM python:3.12-slim
WORKDIR /app
COPY spike/requirements.txt spike/requirements.txt
RUN pip install --no-cache-dir -r spike/requirements.txt
COPY spike spike
# LinkedIn first (it decides whether this IP is usable), then Indeed. Results go to the logs, which is all we need.
# The container then idles for an hour so the logs stay readable, and exits 0 so the platform does not restart it
# (a restart loop would hit LinkedIn again).
CMD ["sh", "-c", "python spike/run_spike.py --source linkedin --out /tmp/out; python spike/run_spike.py --source indeed --out /tmp/out; echo ==== SUMMARY ====; cat /tmp/out/linkedin_summary.json /tmp/out/indeed_summary.json; echo ==== DONE ====; sleep 3600"]
