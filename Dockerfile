FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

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
