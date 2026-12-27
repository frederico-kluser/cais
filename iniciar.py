"""Prepara o ambiente isolado no primeiro uso e inicia o Cais."""

import os
import subprocess
import sys
import venv
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("O Cais precisa do Python 3.11 ou mais recente.")

root = Path(__file__).resolve().parent
env = root / ".venv"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
args = sys.argv[1:]
upgrade = "--atualizar" in args
if upgrade:
    args.remove("--atualizar")
os.chdir(root)
try:
    if not python.exists():
        print("Criando um ambiente Python em .venv…", flush=True)
        venv.create(env, with_pip=True)
    if upgrade or not (env / ".cais-ready").is_file():
        print("Instalando o yt-dlp e seus componentes em .venv…", flush=True)
        subprocess.run([python, "-m", "pip", "install", "-U", "-r", "requirements.txt"], check=True)
        (env / ".cais-ready").touch()
except (OSError, subprocess.CalledProcessError) as exc:
    sys.exit(f"Falha ao preparar o Cais. Confira a conexão e o suporte a venv.\n{exc}")

if "--sem-navegador" in args:
    args.remove("--sem-navegador")
else:
    args.append("--open")
os.execv(str(python), [str(python), "-m", "cais", *args])
