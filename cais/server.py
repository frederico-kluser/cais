"""API restrita à máquina local. Nenhuma rota aceita caminhos de saída."""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from . import __version__, media
from .jobs import Jobs, playlist_folder
from .links import canonical_url

WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = {
    "index.html": "text/html; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "farol.webp": "image/webp",
    "mark.svg": "image/svg+xml",
    "dm.woff2": "font/woff2",
    "OFL.txt": "text/plain; charset=utf-8",
}
STATIC_ROUTES = {f"/{name}": (name, mime) for name, mime in ASSETS.items()}
STATIC_ROUTES["/"] = STATIC_ROUTES["/index.html"]
ID = re.compile("[0-9a-f]{32}")


class CaisServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, folder: Path, port=8765, container=False):
        self.folder_lock = None
        super().__init__(("0.0.0.0" if container else "127.0.0.1", port), Handler)
        self.container = container
        try:
            if os.name == "posix":
                import fcntl

                # Impede outra instância de marcar a fila ativa como interrompida.
                folder.mkdir(parents=True, exist_ok=True)
                self.folder_lock = (folder / ".cais.sqlite3.lock").open("a")
                try:
                    fcntl.flock(self.folder_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise OSError(
                        "O Cais já está usando essa pasta. Escolha outra ou encerre a sessão anterior."
                    ) from exc
            self.jobs = Jobs(folder)
            self.deps = media.dependencies()
        except BaseException:
            self.server_close()
            raise
        self.cache = {}
        self.guard = threading.Lock()
        self.slots = threading.BoundedSemaphore(2)
        self.hosts = {f"{host}:{self.server_port}" for host in ("127.0.0.1", "localhost")}

    def inspect(self, data):
        url = canonical_url(data.get("url"), data.get("scope", "auto"))
        if not self.slots.acquire(blocking=False):
            raise ValueError("Duas análises em andamento. Aguarde um instante.")
        try:
            source = media.inspect_url(url)
        finally:
            self.slots.release()
        key = secrets.token_hex(16)
        now = time.monotonic()
        with self.guard:
            while self.cache and (len(self.cache) >= 32 or next(iter(self.cache.values()))[0] <= now):
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = (now + 7200, source)
        return {"key": key, **source, "subfolder": playlist_folder(source)}

    def enqueue(self, data):
        key = data.get("key")
        if isinstance(key, str):
            with self.guard:
                stamp, source = self.cache.get(key, (0, None))
                if source and stamp > time.monotonic():
                    count = self.jobs.add(
                        source, data.get("selection"), data.get("mode"), data.get("quality")
                    )
                    del self.cache[key]
                    return {"count": count}
        raise ValueError("Análise expirada ou já utilizada. Analise o link novamente.")

    def open_folder(self):
        if self.container:
            return {"path": "./downloads"}
        path = str(self.jobs.folder)
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                command = "open" if sys.platform == "darwin" else "xdg-open"
                subprocess.run([command, path], timeout=5, check=True, capture_output=True)
            return {"opened": True}
        except (OSError, subprocess.SubprocessError):
            return {"path": path}

    def server_close(self):
        super().server_close()
        if hasattr(self, "jobs"):
            self.jobs.close()
        if self.folder_lock:
            self.folder_lock.close()


class Handler(BaseHTTPRequestHandler):
    server: CaisServer
    server_version = "Cais"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, fmt, *args):
        pass

    def _headers(self, status, mime, size, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' https://i.ytimg.com; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
        )
        if filename:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename))
        self.end_headers()

    def respond(self, data, status=200):
        content = json.dumps(data, ensure_ascii=False).encode()
        self._headers(status, "application/json; charset=utf-8", len(content))
        self.wfile.write(content)

    def _allow(self, write=False):
        host = self.headers.get("Host", "").lower()
        origin = self.headers.get("Origin")
        ok = (
            host in self.server.hosts
            and (not origin or origin == "http://" + host)
            and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
        )
        if write:
            ok = (
                ok
                and self.headers.get("X-Cais") == "1"
                and self.headers.get_content_type() == "application/json"
                and not self.headers.get("Transfer-Encoding")
            )
        if not ok:
            self.respond({"error": "Acesso permitido apenas pelo Cais local."}, 403)
        return ok

    def do_GET(self):
        if not self._allow():
            return
        server = self.server
        path = self.path.partition("?")[0]
        if path == "/api/health":
            return self.respond({"ok": True})
        if path == "/api/config":
            return self.respond(
                {
                    "deps": server.deps,
                    "version": __version__,
                    "container": server.container,
                    "path": "./downloads" if server.container else str(server.jobs.folder),
                }
            )
        if path == "/api/state":
            return self.respond(server.jobs.state())
        try:
            if path.startswith("/files/") and ID.fullmatch(path[7:]):
                file = server.jobs.file(path[7:])
                kind = "audio/mpeg" if file.suffix == ".mp3" else "video/mp4"
                with file.open("rb") as data:
                    self._headers(200, kind, os.fstat(data.fileno()).st_size, file.name)
                    shutil.copyfileobj(data, self.wfile, length=256 * 1024)
                return
            if path in STATIC_ROUTES:
                name, mime = STATIC_ROUTES[path]
                asset = WEB / name
                if asset.is_symlink():
                    raise FileNotFoundError()
                data = asset.read_bytes()
                self._headers(200, mime, len(data))
                self.wfile.write(data)
                return
        except FileNotFoundError:
            pass
        except (BrokenPipeError, ConnectionResetError):
            return
        self.respond({"error": "Arquivo não encontrado. Confira a pasta de downloads."}, 404)

    def do_POST(self):
        if not self._allow(write=True):
            return
        try:
            size = self.headers.get("Content-Length", "")
            if not size.isdecimal() or len(size) > 7 or not 0 < int(size) <= 2_000_000:
                return self.respond({"error": "Tamanho de pedido inválido."}, 413)
            try:
                data = json.loads(self.rfile.read(int(size)))
            except (ValueError, RecursionError):
                raise ValueError("Dados do pedido inválidos.") from None
            if not isinstance(data, dict):
                raise ValueError("Envie um objeto JSON.")
            server = self.server
            if self.path == "/api/inspect":
                return self.respond(server.inspect(data))
            if self.path == "/api/queue":
                return self.respond(server.enqueue(data), 202)
            if self.path == "/api/folder":
                return self.respond(server.open_folder())
            job_id = data.get("id", "")
            valid = isinstance(job_id, str) and ID.fullmatch(job_id)
            if self.path == "/api/cancel" and (valid or job_id == "all"):
                server.jobs.cancel(job_id)
            elif self.path == "/api/retry" and valid:
                server.jobs.retry(job_id)
            elif self.path == "/api/clear":
                server.jobs.clear()
            else:
                return self.respond({"error": "Comando inválido."}, 404)
            self.respond({"ok": True})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ValueError as exc:
            self.respond({"error": str(exc)}, 400)
        except media.MediaError as exc:
            self.respond({"error": str(exc)}, 422)
        except (OSError, sqlite3.Error):
            logging.getLogger(__name__).exception("Falha de armazenamento")
            self.respond({"error": "Confira a pasta e o espaço em disco."}, 500)
