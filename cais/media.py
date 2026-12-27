"""Adaptador local para o yt-dlp e o FFmpeg. Nunca expõe URLs de mídia ao cliente."""

from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import shutil
import signal
import ssl
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from .links import canonical_url

Progress = Callable[[int | None, str], None]
_VIDEO_ID = re.compile(r"[a-zA-Z0-9_-]{11}")
_PROGRESS = (
    "download:CAIS|%(info.vcodec)s|%(info.acodec)s|%(progress.status)s|"
    "%(progress.downloaded_bytes)s|%(progress.total_bytes,progress.total_bytes_estimate)s"
)


class MediaError(Exception):
    """Erro de mídia que pode ser exibido na interface."""


def _yt_dlp() -> list[str]:
    if importlib.util.find_spec("yt_dlp") is not None:
        return [sys.executable, "-m", "yt_dlp"]
    executable = shutil.which("yt-dlp")
    return [executable] if executable else []


def _runtime() -> str | None:
    for name, minimum in (("deno", (2, 3)), ("node", (22, 0))):
        executable = shutil.which(name)
        if not executable:
            continue
        try:
            version = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                timeout=4,
                check=True,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        match = re.search(rb"(\d+)\.(\d+)", version)
        if match and tuple(map(int, match.groups())) >= minimum:
            return name
    return None


def dependencies() -> dict[str, bool]:
    return {
        "yt_dlp": bool(_yt_dlp()),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "javascript": bool(_runtime()),
    }


def _command() -> list[str]:
    cmd = _yt_dlp()
    if not cmd:
        raise MediaError("Instale o yt-dlp com os componentes padrão antes de continuar.")
    runtime = _runtime()
    if not runtime:
        raise MediaError("Instale o Deno 2.3+ ou o Node.js 22+ e reinicie o Cais.")
    # No Linux, respeite a cadeia de confiança local mantendo a verificação TLS.
    if sys.platform.startswith("linux"):
        cafile = ssl.get_default_verify_paths().cafile
        if cafile and Path(cafile).is_file():
            cmd.extend(["--compat-options", "no-certifi"])
    return cmd + [
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-remote-components",
        "--no-js-runtimes",
        "--js-runtimes",
        runtime,
        "--encoding",
        "utf-8",
        "--color",
        "never",
        "--no-warnings",
        "--quiet",
        "--socket-timeout",
        "20",
        "--retries",
        "2",
        "--extractor-retries",
        "2",
    ]


def _failure(output: str) -> MediaError:
    # O stderr pode conter links assinados e caminhos privados.
    message = output.casefold()
    causes = (
        (("no space left", "disk full"), "Libere espaço no disco e tente novamente."),
        (("permission denied", "access is denied"), "Sem permissão para gravar nesta pasta."),
        (("private video", "private playlist"), "O conteúdo é privado."),
        (
            ("sign in", "confirm your age", "members-only"),
            "O YouTube exige login ou autorização para este conteúdo.",
        ),
        (
            ("requested format", "no video formats"),
            "Formato indisponível. Tente outra qualidade ou atualize o yt-dlp.",
        ),
        (("unavailable", "not available", "removed"), "Este conteúdo está indisponível no YouTube."),
        (("http error 403", "http error 429"), "O YouTube recusou o acesso. Tente mais tarde."),
        (
            ("certificate verify failed", "certificate_verify_failed"),
            "Não foi possível validar o certificado HTTPS. Confira a data e os certificados do sistema.",
        ),
        (
            ("timed out", "resolve", "network", "connection"),
            "Falha de conexão. Verifique a rede e tente de novo.",
        ),
        (("ffmpeg", "postprocessing"), "O FFmpeg não conseguiu processar o arquivo."),
    )
    for patterns, description in causes:
        if any(pattern in message for pattern in patterns):
            return MediaError(description)
    return MediaError("Falha no yt-dlp. Confira o link e atualize o yt-dlp e seus componentes.")


def _stop(process: subprocess.Popen) -> None:
    """Encerra também o FFmpeg ou o runtime JavaScript iniciado pelo yt-dlp."""
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        elif os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                check=False,
                capture_output=True,
                timeout=5,
            )
    except (OSError, subprocess.SubprocessError):
        pass
    if process.poll() is None:
        process.kill()


def _run(
    cmd: list[str],
    timeout: int,
    *,
    cancel: threading.Event | None = None,
    progress: Callable[[str], None] | None = None,
) -> str:
    if cancel and cancel.is_set():
        raise MediaError("Download cancelado.")
    try:
        process = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if progress else subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            start_new_session=(os.name == "posix"),
        )
    except OSError:
        raise MediaError("Não foi possível iniciar o programa. Verifique a instalação.") from None

    # A leitura dos pipes pode bloquear durante a extração ou o pós-processamento.
    done = threading.Event()
    deadline = time.monotonic() + timeout

    def watchdog() -> None:
        while not done.wait(0.15):
            if (cancel and cancel.is_set()) or time.monotonic() >= deadline:
                _stop(process)
                break

    watcher = threading.Thread(target=watchdog, daemon=True)
    with process:
        watcher.start()
        try:
            if progress:
                tail: deque[str] = deque(maxlen=10)
                for line in process.stdout:
                    if line.startswith("CAIS|"):
                        progress(line.strip())
                    else:
                        tail.append(line[-2048:])
                output, errors = "", "".join(tail)
                process.wait()
            else:
                output, errors = process.communicate()
        finally:
            done.set()
            watcher.join()
            _stop(process)

    if cancel and cancel.is_set():
        raise MediaError("Download cancelado.")
    if time.monotonic() >= deadline:
        raise MediaError("A operação demorou demais. Tente novamente.")
    if process.returncode:
        raise _failure(errors)
    return output


def _author(info: dict) -> str:
    return str(info.get("channel") or info.get("uploader") or "")


def _item(entry: dict) -> dict:
    title = str(entry.get("title") or "Sem título")
    duration = entry.get("duration")
    heights = {
        fmt["height"]
        for fmt in entry.get("formats") or []
        if isinstance(fmt.get("height"), int)
        and fmt["height"] > 0
        and fmt.get("vcodec") != "none"
        and not fmt.get("has_drm")
    }
    available = (
        # O YouTube também lista itens privados só com o identificador.
        bool(entry.get("title") or _author(entry) or duration is not None)
        and entry.get("availability") in (None, "public", "unlisted")
        and entry.get("live_status") not in ("is_live", "is_upcoming", "post_live")
        and not entry.get("is_live")
        and title.casefold() not in ("[private video]", "[deleted video]")
    )
    return {
        "id": entry["id"],
        "title": title,
        "author": _author(entry),
        "duration": int(duration)
        if isinstance(duration, (float, int)) and 0 <= duration < math.inf
        else None,
        "heights": sorted(heights, reverse=True),
        "available": available,
    }


def inspect_url(url: str) -> dict:
    try:
        url = canonical_url(url)
    except ValueError as error:
        raise MediaError(str(error)) from None
    playlist = "/playlist?" in url
    flags = ["--yes-playlist", "--flat-playlist"] if playlist else ["--no-playlist"]
    output = _run(_command() + flags + ["--dump-single-json", "--", url], timeout=180)
    try:
        info = json.loads(output)
    except ValueError:
        raise MediaError("O yt-dlp não retornou metadados válidos.") from None
    if not isinstance(info, dict):
        raise MediaError("O link não retornou dados de mídia.")
    entries = (info.get("entries") or []) if playlist else [info]
    items = [
        _item(entry)
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and _VIDEO_ID.fullmatch(entry["id"])
    ]
    if not items:
        raise MediaError("Nenhum vídeo encontrado. Confira o link e a visibilidade no YouTube.")
    if not playlist and not items[0]["available"]:
        raise MediaError("O vídeo está indisponível, é restrito ou ainda está ao vivo.")
    return {
        "kind": "playlist" if playlist else "video",
        "title": str(info.get("title") or ("Playlist" if playlist else items[0]["title"])),
        "author": _author(info),
        "items": items,
    }


def _format(mode: str, quality: str) -> list[str]:
    if mode == "audio" and quality in ("128", "192", "256", "320"):
        return [
            "-f",
            "ba/b",
            "-x",
            "--audio-format",
            "mp3",
            "--audio-quality",
            quality + "K",
        ]
    if mode == "video" and (quality == "best" or re.fullmatch(r"[1-9][0-9]{0,4}", quality)):
        limit = "" if quality == "best" else f"[height<={quality}]"
        return [
            "-f",
            f"bv*{limit}+ba/b{limit}",
            "-S",
            "height,fps,vcodec:h264,lang,acodec:aac",
            "--merge-output-format",
            "mp4",
            "--remux-video",
            "mp4",
        ]
    raise MediaError("Escolha um formato e uma qualidade válidos.")


def _progress(line: str, mode: str, callback: Progress) -> None:
    fields = line.split("|")
    if len(fields) != 6:
        return
    _, video, audio, status, current, total = fields
    # O yt-dlp reinicia a contagem por faixa. Reserve uma parte para a finalização.
    if mode == "audio":
        start, end, label = 0, 94, "Baixando áudio"
    elif video == "none":
        start, end, label = 80, 94, "Baixando áudio"
    else:
        start, end, label = 0, 80 if audio == "none" else 94, "Baixando vídeo"
    if status == "finished":
        if end == 94:
            label = "Convertendo para MP3" if mode == "audio" else "Finalizando MP4"
        callback(end, label)
    elif current.isdecimal() and total.isdecimal() and int(total) > 0:
        callback(min(end, start + (end - start) * int(current) // int(total)), label)
    else:
        callback(None, label)


def _verify(path: Path, mode: str, quality: str, cancel: threading.Event) -> None:
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise MediaError("Nenhum arquivo foi gerado. O vídeo pode estar indisponível ou ao vivo.")
    try:
        output = _run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_entries",
                "stream=codec_type,codec_name,height:format=duration",
                "-of",
                "json",
                str(path),
            ],
            timeout=20,
            cancel=cancel,
        )
        probe = json.loads(output)
        streams = {stream["codec_type"]: stream for stream in probe["streams"]}
        if float(probe["format"]["duration"]) <= 0:
            raise ValueError
    except (ValueError, TypeError, KeyError, MediaError):
        if cancel.is_set():
            raise MediaError("Download cancelado.") from None
        raise MediaError("O ffprobe não conseguiu validar o arquivo gerado.") from None
    if "audio" not in streams:
        raise MediaError("O arquivo não contém áudio.")
    if mode == "video":
        if "video" not in streams:
            raise MediaError("O arquivo não contém vídeo.")
        if quality != "best" and streams["video"]["height"] > int(quality):
            raise MediaError("O vídeo ultrapassou a resolução selecionada.")
    elif "video" in streams or streams["audio"]["codec_name"] != "mp3":
        raise MediaError("O áudio não foi convertido corretamente para MP3.")


def download(
    video_id: str,
    directory: Path,
    mode: str,
    quality: str,
    on_progress: Progress,
    cancel: threading.Event,
) -> Path:
    """Baixa em uma pasta temporária vazia. Cabe ao chamador mover o resultado."""
    if not _VIDEO_ID.fullmatch(video_id):
        raise MediaError("Identificador de vídeo inválido.")
    if cancel.is_set():
        raise MediaError("Download cancelado.")
    options = _format(mode, quality)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise MediaError("Instale o FFmpeg e o ffprobe para salvar o arquivo.")
    on_progress(None, "Preparando download")
    cmd = _command() + [
        "--no-playlist",
        "--match-filters",
        "!is_live & !is_upcoming",
        "--abort-on-unavailable-fragments",
        "--fragment-retries",
        "3",
        "--newline",
        "--progress",
        "--progress-delta",
        "0.25",
        "--progress-template",
        _PROGRESS,
        "--paths",
        str(directory.resolve()),
        "-o",
        "media.%(ext)s",
        *options,
        "--",
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    _run(cmd, timeout=12 * 3600, cancel=cancel, progress=lambda line: _progress(line, mode, on_progress))
    result = directory / ("media.mp3" if mode == "audio" else "media.mp4")
    on_progress(98, "Verificando arquivo")
    _verify(result, mode, quality, cancel)
    on_progress(100, "Concluído")
    return result
