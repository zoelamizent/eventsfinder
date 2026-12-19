# Cloud server for Ami Events Finder (accounts, live sources, chat, and the web app for phone browsers).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 AMI_HOME=/data AMI_DB=/data/ami_events.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server ./server
COPY web ./web
RUN useradd -m ami && mkdir -p /data && chown ami /data
USER ami
EXPOSE 8080
CMD ["python", "-m", "server.app"]
