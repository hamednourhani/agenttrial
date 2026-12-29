# Checks image for Java 21 with Gradle 8 suites: the toolchain plus Python 3 to run the stage programs.
# Built by docker/build.sh (or: copy programs/ into a folder and `docker build -f Dockerfile` there).
FROM gradle:8.10-jdk21
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
ENV GRADLE_USER_HOME=/tmp/gradle
COPY programs/ /opt/stage/
LABEL org.opencontainers.image.title="agenttrial-stage-java-checks"
WORKDIR /workspace
