FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin-2.9.10@sha256:dcadea25f8b10026c9242f00d966e51563ef3adaee5d25cc9d2ae416835980c6 /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements-pinned.txt ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements-pinned.txt \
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
