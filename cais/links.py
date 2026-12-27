"""Converte links do YouTube em uma de duas URLs de destino fixas."""

import re
from urllib.parse import parse_qs, urlsplit

_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
_VIDEO = re.compile(r"[a-zA-Z0-9_-]{11}")
# O YouTube usa vários tipos de lista, inclusive IDs curtos como WL e LL.
_PLAYLIST = re.compile(r"[a-zA-Z0-9_-]{2,128}")
_INVALID_LINK = "Cole um link de vídeo ou playlist do YouTube."


def canonical_url(value: str, scope: str = "auto") -> str:
    """Em links mistos, prioriza a playlist, salvo se o usuário escolher o vídeo."""
    if scope not in ("auto", "video", "playlist"):
        raise ValueError("Escolha vídeo ou playlist.")
    if not isinstance(value, str) or len(value) > 8192:
        raise ValueError(_INVALID_LINK)
    value = value.strip()
    if not value or re.search(r"[\s\x00-\x1f\x7f\\]", value):
        raise ValueError(_INVALID_LINK)
    if not re.match(r"^https?://", value, re.IGNORECASE):
        value = "https://" + value

    try:
        url = urlsplit(value)
        query = parse_qs(url.query, keep_blank_values=True, max_num_fields=100)
    except ValueError:
        raise ValueError(_INVALID_LINK) from None

    # Comparar a autoridade inteira também exclui credenciais e portas explícitas.
    host = url.netloc.lower()
    if url.scheme not in ("https", "http") or host not in _HOSTS:
        raise ValueError(_INVALID_LINK)
    if any(len(query.get(key, [])) > 1 for key in ("v", "list")):
        raise ValueError("O link contém identificadores repetidos. Copie o link novamente.")

    video = query.get("v", [None])[0]
    playlist = query.get("list", [None])[0]
    path = url.path.removesuffix("/")
    if host == "youtu.be":
        path_video = path.removeprefix("/")
    elif path == "/watch":
        path_video = None
    elif path in ("/playlist", "/embed/videoseries", "/embed"):
        if playlist is None:
            raise ValueError("O link não contém uma playlist.")
        path_video = None
    elif path.startswith(("/shorts/", "/live/", "/embed/")):
        path_video = path.split("/", 2)[2]
    else:
        raise ValueError(_INVALID_LINK)

    if path_video is not None:
        if video is not None and video != path_video:
            raise ValueError("O link aponta para dois vídeos diferentes.")
        video = path_video
    if video is not None and not _VIDEO.fullmatch(video):
        raise ValueError("O identificador do vídeo é inválido.")
    if playlist is not None and not _PLAYLIST.fullmatch(playlist):
        raise ValueError("O identificador da playlist é inválido.")

    if scope == "playlist" or (scope == "auto" and playlist is not None):
        if playlist is None:
            raise ValueError("O link não contém uma playlist.")
        return f"https://www.youtube.com/playlist?list={playlist}"
    if video is None:
        raise ValueError("O link não contém um vídeo.")
    return f"https://www.youtube.com/watch?v={video}"
