"""Fila sequencial local. Histórico e arquivos ficam no mesmo diretório."""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import media

ACTIVE = ("waiting", "running")
AUDIO_RATES = {"128", "192", "256", "320"}


def validate_format(mode, quality):
    if isinstance(quality, str):
        if mode == "audio" and quality in AUDIO_RATES:
            return
        if mode == "video" and (
            quality == "best" or (re.fullmatch(r"[1-9][0-9]{1,4}", quality) and int(quality) <= 16384)
        ):
            return
    raise ValueError("Escolha um formato e uma qualidade válidos.")


def safe_stem(title: str) -> str:
    # Remove controles e caracteres inválidos em NTFS, inclusive em nomes vindos de terceiros.
    name = "".join(ch for ch in title if not unicodedata.category(ch).startswith("C"))
    name = unicodedata.normalize("NFC", name)
    name = re.sub(r'[<>:"/\\|?*]+', " ", name)
    name = " ".join(name.split()).strip(" .")
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)", name, re.IGNORECASE):
        name = "_" + name
    name = name.encode("utf-8")[:160].decode("utf-8", "ignore").rstrip(" .")
    return name or "Download"


def playlist_folder(source: dict) -> str:
    return safe_stem(source["title"]) if source["kind"] == "playlist" else ""


def publish(source: Path, folder: Path, stem: str) -> Path:
    """Reserva o nome sem sobrescrever originais nem seguir atalhos preexistentes."""
    for i in range(1, 10001):
        suffix = "" if i == 1 else f" ({i})"
        target = folder / f"{stem}{suffix}{source.suffix}"
        try:
            target.touch(exist_ok=False)
        except FileExistsError:
            continue
        try:
            return source.replace(target)
        except OSError:
            target.unlink(missing_ok=True)
            raise
    raise OSError("Não há nome disponível para o arquivo.")


class Jobs:
    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Condition()
        self.current = None
        self.stopping = False
        self.db = sqlite3.connect(self.folder / ".cais.sqlite3", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, video TEXT, title TEXT, author TEXT,
              mode TEXT, quality TEXT, prefix TEXT, status TEXT DEFAULT 'waiting',
              note TEXT DEFAULT 'Aguardando', filename TEXT, size INTEGER, ended INTEGER
            )""")
        # Não iniciar transferências de uma sessão anterior sem confirmação.
        with self.db:
            if "subfolder" not in {row["name"] for row in self.db.execute("PRAGMA table_info(jobs)")}:
                self.db.execute("ALTER TABLE jobs ADD COLUMN subfolder TEXT NOT NULL DEFAULT ''")
            self.db.execute(
                """UPDATE jobs SET status='error', note='Interrompido ao fechar o Cais.',
                            ended=? WHERE status IN ('waiting','running')""",
                (int(time.time()),),
            )
        self.thread = threading.Thread(target=self._worker, name="cais-worker", daemon=True)
        self.thread.start()

    def add(self, source, selection, mode, quality):
        validate_format(mode, quality)
        items = source["items"]
        if not isinstance(selection, list) or not selection or len(selection) > len(items):
            raise ValueError("Selecione pelo menos um vídeo.")
        if any(
            type(n) is not int or n < 0 or n >= len(items) or not items[n]["available"] for n in selection
        ):
            raise ValueError("A seleção inclui um vídeo inválido ou indisponível.")
        if len(set(selection)) != len(selection):
            raise ValueError("A seleção contém posições repetidas.")
        rows = []
        subfolder = playlist_folder(source)
        for index in sorted(selection):
            value = items[index]
            prefix = (
                f"{index + 1:0{max(2, len(str(len(items))))}d} - " if source["kind"] == "playlist" else ""
            )
            rows.append(
                (uuid4().hex, value["id"], value["title"], value["author"], mode, quality, prefix, subfolder)
            )
        with self.lock, self.db:
            self.db.executemany(
                """INSERT INTO jobs (id,video,title,author,mode,quality,prefix,subfolder)
                                    VALUES (?,?,?,?,?,?,?,?)""",
                rows,
            )
            self.lock.notify()
        return len(rows)

    def _worker(self):
        while True:
            with self.lock:
                if self.stopping:
                    return
                row = self.db.execute(
                    "SELECT * FROM jobs WHERE status='waiting' ORDER BY rowid LIMIT 1"
                ).fetchone()
                if row is None:
                    self.lock.wait()
                    continue
                cancel = threading.Event()
                self.current = {"id": row["id"], "cancel": cancel, "progress": None, "note": "Preparando…"}
                with self.db:
                    self.db.execute("UPDATE jobs SET status='running' WHERE id=?", (row["id"],))
            self._transfer(row, cancel)

    def _progress(self, percent, message):
        with self.lock:
            if self.current and not self.current["cancel"].is_set():
                self.current.update(progress=percent, note=message)

    def _destination(self, subfolder: str) -> Path:
        if not subfolder:
            return self.folder
        path = self.folder / subfolder
        if (
            path.parent != self.folder
            or path.name != subfolder
            or subfolder == ".."
            or path.is_symlink()
            or path.resolve() != path
        ):
            raise FileNotFoundError("Pasta da playlist inválida.")
        return path

    def _transfer(self, row, cancel):
        result = None
        size = None
        status, message = "error", "Não foi possível concluir o download."
        try:
            folder = self._destination(row["subfolder"])
            folder.mkdir(exist_ok=True)
            with TemporaryDirectory(prefix=".cais-", dir=self.folder, ignore_cleanup_errors=True) as temp:
                output = media.download(
                    row["video"], Path(temp), row["mode"], row["quality"], self._progress, cancel
                )
                if (
                    output.is_symlink()
                    or output.resolve().parent != Path(temp)
                    or output.suffix != (".mp3" if row["mode"] == "audio" else ".mp4")
                    or not output.is_file()
                    or not output.stat().st_size
                ):
                    raise media.MediaError("O arquivo final não foi gerado corretamente.")
                with self.lock:
                    if not cancel.is_set():
                        size = output.stat().st_size
                        folder = self._destination(row["subfolder"])
                        result = publish(output, folder, row["prefix"] + safe_stem(row["title"])).name
                        status, message = "done", "Concluído"
        except media.MediaError as exc:
            message = str(exc)
        except OSError:
            message = "Confira o espaço livre e a permissão de escrita na pasta de downloads."
        except Exception:
            logging.getLogger(__name__).exception("Falha inesperada durante um download")
        with self.lock, self.db:
            if cancel.is_set() and result is None:
                status, message = "canceled", "Cancelado"
            self.db.execute(
                """UPDATE jobs SET status=?,note=?,filename=?,size=?,ended=? WHERE id=?""",
                (status, message, result, size, int(time.time()), row["id"]),
            )
            self.current = None

    def state(self):
        with self.lock:
            rows = [
                dict(r)
                for r in self.db.execute(
                    "SELECT * FROM jobs WHERE status IN ('waiting','running') ORDER BY rowid"
                )
            ]
            if self.current and rows:
                rows[0].update(progress=self.current["progress"], note=self.current["note"])
            history = [
                dict(r)
                for r in self.db.execute(
                    """SELECT * FROM jobs WHERE status NOT IN ('waiting','running')
                   ORDER BY ended DESC, rowid DESC LIMIT 200"""
                )
            ]
        return {"active": rows, "history": history}

    def cancel(self, job_id):
        with self.lock, self.db:
            if self.current and job_id in ("all", self.current["id"]):
                self.current["cancel"].set()
                self.current["note"] = "Cancelando…"
            self.db.execute(
                """UPDATE jobs SET status='canceled',note='Cancelado',ended=?
                               WHERE status='waiting' AND (?='all' OR id=?)""",
                (int(time.time()), job_id, job_id),
            )

    def retry(self, job_id):
        with self.lock, self.db:
            change = self.db.execute(
                """UPDATE jobs SET status='waiting',note='Aguardando',ended=NULL
                WHERE id=? AND status IN ('error','canceled')""",
                (job_id,),
            )
            if not change.rowcount:
                raise ValueError("Este item não pode ser reiniciado.")
            self.lock.notify()

    def clear(self):
        with self.lock, self.db:
            self.db.execute("DELETE FROM jobs WHERE status NOT IN ('waiting','running')")

    def file(self, job_id):
        with self.lock:
            row = self.db.execute(
                "SELECT filename,subfolder FROM jobs WHERE id=? AND status='done'", (job_id,)
            ).fetchone()
        if row:
            folder = self._destination(row["subfolder"])
            path = folder / row["filename"]
            if (
                path.is_file()
                and not path.is_symlink()
                and path.resolve().parent == folder
                and path.name == row["filename"]
                and path.suffix in (".mp4", ".mp3")
            ):
                return path
        raise FileNotFoundError()

    def close(self):
        with self.lock:
            self.stopping = True
            if self.current:
                self.current["cancel"].set()
            self.lock.notify()
        self.thread.join(timeout=12)
        if not self.thread.is_alive():
            self.db.close()
