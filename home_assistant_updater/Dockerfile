ARG BUILD_FROM=docker.io/library/python:3.13-slim
FROM ${BUILD_FROM}
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN pip install --no-cache-dir --requirement requirements.txt
COPY updater ./updater
EXPOSE 8099
HEALTHCHECK --interval=30s --timeout=4s --start-period=15s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8099/healthz', timeout=3).close()"]
ENTRYPOINT ["python", "-m", "updater"]
