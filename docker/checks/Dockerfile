# Stage image: smoke check, gate and metrics for Python suites.
# Built by docker/build.sh. Context: a folder holding dist/*.whl and programs/.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY dist/ /tmp/dist/
RUN pip install --no-cache-dir /tmp/dist/*.whl && rm -rf /tmp/dist
COPY programs/ /opt/stage/
LABEL org.opencontainers.image.title="agenttrial-stage-checks"
WORKDIR /workspace
