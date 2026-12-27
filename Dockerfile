FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin-2.9.10 /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m yt_dlp --version \
    && deno --version && ffmpeg -version && ffprobe -version

COPY cais/ ./cais/
COPY web/ ./web/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    CAIS_CONTAINER=1 CAIS_DIR=/downloads \
    HOME=/tmp DENO_DIR=/tmp/deno DENO_NO_UPDATE_CHECK=1

RUN install -d -o 1000 -g 1000 /downloads
USER 1000:1000
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=3).close()"]
CMD ["python", "-m", "cais"]
