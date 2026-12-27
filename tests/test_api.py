"""Integração HTTP com a fila, o SQLite e a pasta reais, sem acesso ao YouTube."""

import json
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cais import media
from cais.server import CaisServer

VIDEO = "A-b_c012345"
PLAYLIST = "PL01-Ab_CDefg1234567890hijklmnopqrs"
LINK = f"https://youtu.be/{VIDEO}?list={PLAYLIST}&index=4"


def inspect_example(url):
    playlist = "/playlist?" in url
    items = [
        {
            "id": video,
            "title": title,
            "author": "Cais",
            "duration": 30,
            "available": index != 1,
            "heights": [] if playlist else [1080, 720],
        }
        for index, (video, title) in enumerate(
            [
                (VIDEO, "Início"),
                ("_1234567890", "Privado"),
                ("abcdefghijk", "Pausa"),
                ("1234567890a", "Fim"),
            ]
        )
    ]
    return {
        "kind": "playlist" if playlist else "video",
        "title": "Exemplo",
        "author": "Cais",
        "items": items if playlist else items[:1],
    }


def download_example(video, folder, mode, quality, progress, cancel):
    output = folder / ("media.mp3" if mode == "audio" else "media.mp4")
    output.write_bytes(video.encode())
    return output


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.inspect = self.patch_media("inspect_url", side_effect=inspect_example)
        self.download = self.patch_media("download", side_effect=download_example)
        self.patch_media(
            "dependencies", return_value=dict.fromkeys(["yt_dlp", "ffmpeg", "ffprobe", "javascript"], True)
        )
        server = CaisServer(self.folder, port=0)
        self.addCleanup(server.server_close)
        self.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

    def patch_media(self, name, **kwargs):
        replacement = patch.object(media, name, **kwargs)
        self.addCleanup(replacement.stop)
        return replacement.start()

    def request(self, path, data=None, status=200, headers=None):
        method = "GET" if data is None else "POST"
        body = json.dumps(data).encode() if data is not None else None
        fields = {"Origin": f"http://127.0.0.1:{self.port}", "Sec-Fetch-Site": "same-origin"}
        if body:
            fields.update({"X-Cais": "1", "Content-Type": "application/json"})
        fields.update(headers or {})
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body, fields)
            response = conn.getresponse()
            payload = response.read()
            self.assertEqual(response.status, status, payload)
            if response.headers.get_content_type() == "application/json":
                return json.loads(payload)
            return response.headers, payload
        finally:
            conn.close()

    def finished(self, count):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = self.request("/api/state")
            if not state["active"] and len(state["history"]) == count:
                return state["history"]
            time.sleep(0.01)
        self.fail(f"A fila não terminou no tempo esperado. Estado: {state}")

    def test_playlist_selected_positions_keep_order_and_filename_numbers(self):
        info = self.request("/api/inspect", {"url": LINK})
        self.assertEqual(info["subfolder"], "Exemplo")
        self.inspect.assert_called_once_with(f"https://www.youtube.com/playlist?list={PLAYLIST}")
        self.assertEqual(len(info["items"]), 4)
        job = {"key": info["key"], "selection": [3, 0], "mode": "video", "quality": "720"}
        self.assertEqual(self.request("/api/queue", job, 202), {"count": 2})
        self.request("/api/queue", job, 400)  # A análise só pode ser usada uma vez.
        history = self.finished(2)
        self.assertEqual([call.args[0] for call in self.download.call_args_list], [VIDEO, "1234567890a"])
        self.assertEqual({row["filename"] for row in history}, {"01 - Início.mp4", "04 - Fim.mp4"})
        for row in history:
            self.assertEqual((row["status"], row["quality"]), ("done", "720"))
            self.assertEqual(row["subfolder"], "Exemplo")
            self.assertTrue((self.folder / "Exemplo" / row["filename"]).is_file())
            headers, content = self.request("/files/" + row["id"])
            self.assertEqual(headers.get_content_type(), "video/mp4")
            self.assertIn("attachment", headers["Content-Disposition"])
            self.assertEqual(content, row["video"].encode())
            self.assertEqual(row["size"], len(content))

    def test_folder_comes_from_playlist_not_request_body(self):
        metadata = inspect_example(f"https://www.youtube.com/playlist?list={PLAYLIST}")
        metadata["title"] = "../ Aulas: ação / 2026"
        self.inspect.side_effect = None
        self.inspect.return_value = metadata
        folder = self.folder / "Aulas ação 2026"
        folder.mkdir()
        original = folder / "01 - Início.mp3"
        original.write_bytes(b"anterior")
        info = self.request("/api/inspect", {"url": LINK})
        self.assertEqual(info["subfolder"], folder.name)
        self.request(
            "/api/queue",
            {
                "key": info["key"],
                "selection": [0],
                "mode": "audio",
                "quality": "128",
                "subfolder": "../injetado",
            },
            202,
        )
        (row,) = self.finished(1)
        self.assertEqual(row["filename"], "01 - Início (2).mp3")
        self.assertEqual((folder / row["filename"]).read_bytes(), VIDEO.encode())
        self.assertEqual(original.read_bytes(), b"anterior")

    def test_playlist_symlink_blocks_writing_and_serving(self):
        folder = self.folder / "Exemplo"
        other = self.folder / "Outra pasta"
        other.mkdir()
        try:
            folder.symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest("O sistema não permite links simbólicos.")
        key = self.request("/api/inspect", {"url": LINK})["key"]
        self.request("/api/queue", {"key": key, "selection": [0], "mode": "video", "quality": "best"}, 202)
        (row,) = self.finished(1)
        self.assertEqual(row["status"], "error")
        self.download.assert_not_called()
        self.assertEqual(list(other.iterdir()), [])
        folder.unlink()
        self.request("/api/retry", {"id": row["id"]})
        (row,) = self.finished(1)
        self.assertEqual(row["status"], "done")
        (folder / row["filename"]).rename(other / row["filename"])
        folder.rmdir()
        folder.symlink_to(other, target_is_directory=True)
        self.request("/files/" + row["id"], status=404)

    def test_video_only_scope_audio_output_and_clear_preserve_files(self):
        original = self.folder / "Início.mp3"
        original.write_bytes(b"anterior")
        info = self.request("/api/inspect", {"url": LINK, "scope": "video"})
        self.assertEqual(info["subfolder"], "")
        self.inspect.assert_called_once_with(f"https://www.youtube.com/watch?v={VIDEO}")
        self.assertEqual(info["items"][0]["heights"], [1080, 720])
        self.request(
            "/api/queue", {"key": info["key"], "mode": "audio", "quality": "192", "selection": [0]}, 202
        )
        (row,) = self.finished(1)
        self.assertEqual(self.download.call_args.args[2:4], ("audio", "192"))
        self.assertEqual(row["filename"], "Início (2).mp3")
        path = "/files/" + row["id"]
        headers, content = self.request(path)
        self.assertEqual(headers.get_content_type(), "audio/mpeg")
        self.assertEqual(content, VIDEO.encode())
        self.request("/api/clear", {})
        self.assertEqual(self.request("/api/state")["history"], [])
        self.request(path, status=404)
        self.assertEqual(original.read_bytes(), b"anterior")
        self.assertEqual((self.folder / row["filename"]).read_bytes(), content)

    def test_invalid_selection_or_quality_keeps_analysis_available(self):
        key = self.request("/api/inspect", {"url": LINK})["key"]
        job = {"key": key, "mode": "audio", "quality": "128", "selection": [0]}
        for positions in ([], [-1], [4], [True], [1], [0, 0], [0, 1], ["2"], None):
            with self.subTest(positions=positions):
                self.request("/api/queue", {**job, "selection": positions}, 400)
        self.request("/api/queue", {**job, "quality": "1080"}, 400)
        self.assertEqual(self.request("/api/state"), {"active": [], "history": []})
        self.download.assert_not_called()
        self.request("/api/queue", job, 202)
        self.assertEqual(self.finished(1)[0]["status"], "done")

    def test_cancel_running_and_waiting_then_retry_one(self):
        started = threading.Event()

        def wait_for_cancel(video, folder, mode, quality, progress, cancel):
            progress(40, "Baixando")
            started.set()
            if not cancel.wait(5):
                raise media.MediaError("Tempo esgotado")
            raise media.MediaError("Cancelado")

        self.download.side_effect = wait_for_cancel
        key = self.request("/api/inspect", {"url": LINK})["key"]
        self.request("/api/queue", {"key": key, "selection": [0, 2], "mode": "video", "quality": "best"}, 202)
        self.assertTrue(started.wait(5))
        running, waiting = self.request("/api/state")["active"]
        self.assertEqual((running["status"], running["progress"]), ("running", 40))
        self.assertEqual(waiting["status"], "waiting")
        self.request("/api/cancel", {"id": "all"})
        self.assertEqual({row["status"] for row in self.finished(2)}, {"canceled"})
        self.download.assert_called_once()
        self.assertEqual(list(self.folder.glob("*.mp4")), [])
        self.download.side_effect = download_example
        self.request("/api/retry", {"id": waiting["id"]})
        done = {row["id"]: row["status"] for row in self.finished(2)}
        self.assertEqual(done, {running["id"]: "canceled", waiting["id"]: "done"})
        self.assertTrue((self.folder / "Exemplo" / "03 - Pausa.mp4").is_file())

    def test_only_public_assets_are_served(self):
        with patch("cais.server.WEB", self.folder):
            (self.folder / "index.html").write_bytes(b"Cais")
            (self.folder / "rascunho.txt").write_bytes(b"Anotacoes")
            self.assertEqual(self.request("/")[1], b"Cais")
            self.assertEqual(self.request("/index.html?v=1")[1], b"Cais")
            self.request("/rascunho.txt", status=404)

    def test_local_access_and_media_errors(self):
        self.assertTrue(self.request("/api/health")["ok"])
        self.assertEqual(self.request("/api/config")["path"], str(self.folder.resolve()))
        for fields in (
            {"Host": "example.invalid"},
            {"Origin": "https://example.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
            {"X-Cais": ""},
            {"Content-Type": "text/plain"},
        ):
            with self.subTest(headers=fields):
                self.request("/api/inspect", {"url": LINK}, 403, fields)
        self.request("/api/inspect", {"url": "https://example.invalid"}, 400)
        self.inspect.assert_not_called()
        self.inspect.side_effect = media.MediaError("Vídeo indisponível")
        self.assertEqual(self.request("/api/inspect", {"url": LINK}, 422), {"error": "Vídeo indisponível"})
        self.request("/files/.cais.sqlite3", status=404)


if __name__ == "__main__":
    unittest.main()
