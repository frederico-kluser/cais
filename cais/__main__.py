import argparse
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from .server import CaisServer


def default_folder() -> Path:
    """Usa o diretório de vídeos configurado pelo desktop Linux."""
    home = Path.home()
    if not sys.platform.startswith("linux"):
        return home / "Downloads" / "Cais"
    try:
        configured = subprocess.run(
            ["xdg-user-dir", "VIDEOS"], check=True, capture_output=True, text=True, timeout=3
        ).stdout.strip()
        path = Path(configured)
        # O XDG devolve a própria home quando a pasta está desativada.
        if path.is_absolute() and path != home:
            return path
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return home / ("Vídeos" if (home / "Vídeos").is_dir() else "Videos")


def main():
    parser = argparse.ArgumentParser(
        prog="python -m cais", description="Cais • vídeos e playlists no localhost"
    )
    parser.add_argument("--port", type=int, default=8765, help="porta local (8765)")
    parser.add_argument(
        "--dir",
        type=Path,
        default=os.getenv("CAIS_DIR") or None,
        help="pasta base dos downloads (no Linux, Vídeos)",
    )
    parser.add_argument("--open", action="store_true", help="abrir o navegador")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Escolha uma porta entre 1 e 65535.")
    try:
        folder = args.dir.expanduser() if args.dir else default_folder()
        server = CaisServer(folder, args.port, os.getenv("CAIS_CONTAINER") == "1")
    except (OSError, sqlite3.Error) as exc:
        parser.error(f"Confira a porta e as permissões da pasta de downloads. {exc}")
    address = f"http://localhost:{server.server_port}"
    print(
        f"\nCais disponível em {address}\nArquivos em {server.jobs.folder}\nCtrl+C para sair.\n", flush=True
    )
    if args.open:
        threading.Timer(0.5, webbrowser.open, args=(address,)).start()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        with server:
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nCais encerrado.")


if __name__ == "__main__":
    main()
