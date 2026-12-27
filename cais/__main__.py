import argparse
import errno
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from .server import CaisServer
from .terminal import choose_folder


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


def start_server(folder: Path, port: int | None, terminal: bool) -> CaisServer:
    container = not terminal and os.getenv("CAIS_CONTAINER") == "1"
    if not terminal or port is not None:
        return CaisServer(folder, port or 8765, container)
    for candidate in (8765, 8766):
        try:
            return CaisServer(folder, candidate, False)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise
    return CaisServer(folder, 0, False)


def main(argv=None, *, terminal=False, open_browser=False):
    parser = argparse.ArgumentParser(
        prog="youtube" if terminal else "python -m cais",
        description="Cais • vídeos e playlists no localhost",
    )
    parser.add_argument("--port", type=int, help="porta local (8765)")
    destination = parser.add_mutually_exclusive_group()
    if terminal:
        destination.add_argument("pasta", type=Path, nargs="?", help="destino (pergunta se omitido)")
    destination.add_argument(
        "--dir",
        type=Path,
        help="pasta base dos downloads (no Linux, Vídeos)",
    )
    browser = parser.add_mutually_exclusive_group()
    browser.add_argument("--open", action="store_true", default=open_browser, help="abrir o navegador")
    browser.add_argument("--sem-navegador", action="store_false", dest="open", help="só mostrar o endereço")
    args = parser.parse_args(argv)
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("Escolha uma porta entre 1 e 65535.")
    try:
        folder = args.dir or getattr(args, "pasta", None)
        if folder is None:
            configured = os.getenv("CAIS_DIR")
            folder = Path(configured) if configured else default_folder()
            if terminal:
                folder = choose_folder(folder)
        server = start_server(folder.expanduser(), args.port, terminal)
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        parser.error(f"Confira a porta e as permissões da pasta de downloads. {exc}")
    address = f"http://localhost:{server.server_port}"
    opener = None
    try:
        with server:
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            print(
                f"\nCais disponível em {address}\nArquivos em {server.jobs.folder}\nCtrl+C para sair.\n",
                flush=True,
            )
            if args.open:
                opener = threading.Timer(0.5, webbrowser.open, args=(address,))
                opener.daemon = True
                opener.start()
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nCais encerrado.")
    finally:
        if opener:
            opener.cancel()


if __name__ == "__main__":
    main()
