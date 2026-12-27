#!/usr/bin/env python3
"""Prepara o ambiente isolado e inicia o Cais em primeiro plano."""

import os
import subprocess
import sys
import venv
from pathlib import Path


def start():
    if sys.version_info < (3, 11):
        sys.exit("O Cais precisa do Python 3.11 ou mais recente.")

    root = Path(__file__).resolve().parent
    env = root / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    args = sys.argv[1:]
    upgrade = "--atualizar" in args
    if upgrade:
        args.remove("--atualizar")
    try:
        if not python.exists():
            print("Criando um ambiente Python em .venv…", flush=True)
            venv.create(env, with_pip=True)
        if upgrade or not (env / ".cais-ready").is_file():
            print("Instalando o yt-dlp e seus componentes em .venv…", flush=True)
            options = (
                ["-U", "-r", "requirements.txt"]
                if upgrade
                else ["--require-hashes", "-r", "requirements-pinned.txt"]
            )
            subprocess.run([python, "-m", "pip", "install", *options], cwd=root, check=True)
            (env / ".cais-ready").touch()
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Falha ao preparar o Cais. Confira a conexão e o suporte a venv.\n{exc}")

    # Preserve o diretório de chamada para que caminhos relativos funcionem de qualquer terminal.
    if Path(sys.prefix).resolve() != env:
        os.execv(str(python), [str(python), sys.argv[0], *args])

    from cais.__main__ import main

    main(args, terminal=Path(sys.argv[0]).name == "youtube", open_browser=True)


if __name__ == "__main__":
    try:
        start()
    except (EOFError, KeyboardInterrupt):
        print("\nCais encerrado.")
