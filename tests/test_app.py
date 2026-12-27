"""Teste da interface HTTP até o arquivo final, sem tráfego para o YouTube."""

import json
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from cais import media
from cais.server import CaisServer


class EndToEnd(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.root = root
        server = CaisServer(root / "Minha pasta", port=0)
        self.addCleanup(server.server_close)
        self.base = f"http://localhost:{server.server_port}"
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)

    def call(self, path, payload=None):
        request = urllib.request.Request(self.base + path)
        if payload is not None:
            request.add_header("Content-Type", "application/json")
            request.add_header("X-Cais", "1")
            request.add_header("Origin", self.base)
            request.data = json.dumps(payload).encode()
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            if response.headers.get_content_type() == "application/json":
                return json.loads(body)
            return body

    def test_local_assets(self):
        page = self.call("/")
        for name in ("mark.svg", "style.css", "app.js"):
            self.assertIn(name.encode(), page)
            self.assertGreater(len(self.call("/" + name)), 100)
        self.assertTrue(self.call("/dm.woff2").startswith(b"wOF2"))
        self.assertIn(b"WEBP", self.call("/farol.webp")[:16])

    def test_generated_clip_to_final_file(self):
        if not all(self.call("/api/config")["deps"].values()):
            self.skipTest("Instale yt-dlp, FFmpeg, ffprobe e o runtime JavaScript.")
        clip = self.root / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=12",
                "-f",
                "lavfi",
                "-i",
                "anullsrc",
                "-t",
                "1",
                "-c:v",
                "mpeg4",
                "-c:a",
                "aac",
                str(clip),
            ],
            timeout=20,
            check=True,
        )
        info = self.root / "clip.json"
        video = "CaisTeste01"
        link = "https://www.youtube.com/watch?v=" + video
        info.write_text(
            json.dumps(
                {
                    "extractor": "test",
                    "extractor_key": "Test",
                    "id": video,
                    "title": "Cena / litoral",
                    "duration": 1,
                    "formats": [
                        {
                            "format_id": "v360",
                            "url": clip.as_uri(),
                            "height": 360,
                            "vcodec": "mpeg4",
                            "acodec": "aac",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        original = media._run

        def offline(cmd, *args, **kwargs):
            # A substituição existe só dentro do teste. O app recusa links locais.
            if "--" in cmd:
                self.assertEqual(cmd[-2:], ["--", link])
                cmd = cmd[:-2] + ["--enable-file-urls", "--load-info-json", str(info)]
            return original(cmd, *args, **kwargs)

        with patch.object(media, "_run", side_effect=offline):
            metadata = self.call("/api/inspect", {"url": link})
            self.assertEqual(metadata["items"][0]["heights"], [360])
            self.call(
                "/api/queue", {"key": metadata["key"], "selection": [0], "mode": "video", "quality": "360"}
            )
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                state = self.call("/api/state")
                if state["history"]:
                    break
                time.sleep(0.1)
            (row,) = state["history"]
            self.assertEqual(row["status"], "done", row["note"])
            self.assertEqual(row["filename"], "Cena litoral.mp4")
            self.assertEqual(self.call("/files/" + row["id"]), clip.read_bytes())


if __name__ == "__main__":
    unittest.main()
