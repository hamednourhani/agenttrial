# Stage image: smoke check, gate and metrics for Python suites.
# Built by docker/build.sh (or: copy programs/ and requirements-checks.txt into a folder and `docker build -f Dockerfile` there).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements-checks.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY programs/ /opt/stage/
LABEL org.opencontainers.image.title="agenttrial-stage-checks"
WORKDIR /workspace
