"""Seleção local de diretório para o comando youtube."""

import shutil
import subprocess
import sys
from pathlib import Path


def browse_folder() -> str:
    if sys.platform == "darwin":
        command = ["osascript", "-e", 'POSIX path of (choose folder with prompt "Onde salvar os vídeos?")']
    elif shutil.which("kdialog"):
        command = ["kdialog", "--getexistingdirectory", str(Path.home())]
    elif shutil.which("zenity"):
        command = ["zenity", "--file-selection", "--directory", "--title=Onde salvar os vídeos?"]
    else:
        print("Seletor gráfico indisponível. Digite o caminho.")
        return ""
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    return result.stdout.rstrip("\n") if result.returncode == 0 else ""


def choose_folder(default: Path) -> Path:
    print(f"\nPasta padrão: {default.expanduser().resolve()}\n")
    while True:
        answer = input("Onde salvar? [Enter = padrão | ? = escolher na janela | caminho] ").strip()
        try:
            if answer == "?":
                answer = browse_folder()
                if not answer:
                    continue
            elif len(answer) > 1 and answer[0] == answer[-1] and answer[0] in ('"', "'"):
                answer = answer[1:-1]
            elif sys.platform != "win32":
                answer = answer.replace("\\ ", " ")
            folder = Path(answer or default).expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"Não foi possível usar essa pasta. {exc}")
