# hr-job-alerts: the poller. On Railway: attach a volume at /data, set the three variables, and give the service a cron
# schedule of */5 * * * * (or use `hr-job-alerts serve` as the start command for an always-on service).
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HRJA_DATA_DIR=/data HRJA_CONFIG_DIR=/app/config \
    HRJA_REQUIRE_MOUNT=/data
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src src
# The [indeed] extra brings python-jobspy==1.1.82 (pinned in pyproject.toml) for the Indeed source.
RUN pip install --no-cache-dir ".[indeed]"
COPY config config
CMD ["hr-job-alerts", "tick"]
