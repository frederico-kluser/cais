"""Confere a criação de nomes para playlists com títulos Unicode gerados localmente."""

import sys
from pathlib import PurePosixPath, PureWindowsPath

import atheris

from cais.jobs import safe_stem


@atheris.instrument_func
def check_title(data: bytes) -> None:
    title = data.decode("utf-8", errors="replace")
    name = safe_stem(title)
    assert name and name == name.strip(" .")
    assert PurePosixPath(name).parts == PureWindowsPath(name).parts == (name,)
    assert len(name.encode("utf-8")) <= 160
    assert safe_stem(name) == name


if __name__ == "__main__":
    atheris.instrument_func(safe_stem)
    atheris.Setup(sys.argv, check_title)
    atheris.Fuzz()
