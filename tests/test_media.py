"""Testes sem acesso ao YouTube, com integração de mídia sintética quando instalada."""

import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cais import media

VIDEO_ID = "01234567890"
VIDEO_URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


class MediaTests(unittest.TestCase):
    def inspect(self, data, url=VIDEO_URL):
        with (
            patch.object(media, "_command", return_value=["yt-dlp"]),
            patch.object(media, "_run", return_value=json.dumps(data)) as run,
        ):
            result = media.inspect_url(url)
            return result, run.call_args.args[0]

    def test_inspection_filters_formats_and_secrets(self):
        data = {
            "id": VIDEO_ID,
            "title": "Aula 1",
            "uploader": "Canal",
            "duration": 23.75,
            "formats": [
                {"height": 360, "vcodec": "avc1", "url": "URL_PRIVADA"},
                {"height": 360, "vcodec": "vp9"},
                {"height": 1080, "vcodec": "av1"},
                {"height": 1440, "vcodec": "av1", "has_drm": True},
                {"height": 90, "vcodec": "none"},
                {"vcodec": "none"},
            ],
        }
        result, cmd = self.inspect(data)
        self.assertEqual(result["kind"], "video")
        self.assertEqual(
            result["items"],
            [
                {
                    "id": VIDEO_ID,
                    "title": "Aula 1",
                    "author": "Canal",
                    "duration": 23,
                    "heights": [1080, 360],
                    "available": True,
                }
            ],
        )
        self.assertIn("--no-playlist", cmd)
        self.assertNotIn("URL_PRIVADA", json.dumps(result))

    def test_flat_playlist_preserves_order_and_duplicates(self):
        entry = {"id": VIDEO_ID, "title": "Episódio", "channel": "Canal"}
        source = {
            "title": "Lista",
            "entries": [
                entry,
                None,
                {"id": "inválido"},
                {**entry, "title": "[Deleted video]"},
                {**entry, "availability": "private"},
                {**entry, "live_status": "is_live"},
                entry,
            ],
        }
        result, cmd = self.inspect(source, "https://www.youtube.com/playlist?list=PL12345")
        self.assertEqual(result["kind"], "playlist")
        self.assertIn("--flat-playlist", cmd)
        self.assertEqual([item["available"] for item in result["items"]], [True, False, False, False, True])
        self.assertIsNone(result["items"][0]["duration"])

    def test_rejects_unavailable_inputs(self):
        with self.assertRaises(media.MediaError):
            self.inspect({"id": VIDEO_ID, "is_live": True})
        with self.assertRaises(media.MediaError):
            self.inspect({"entries": []}, "https://www.youtube.com/playlist?list=PL12345")
        with self.assertRaises(media.MediaError):
            media.inspect_url("https://example.org/")
        with self.assertRaises(media.MediaError):
            media.download("-version", Path("."), "video", "best", Mock(), threading.Event())

    def test_playlist_placeholder_without_metadata_is_not_selected(self):
        result, _ = self.inspect(
            {
                "entries": [
                    {"id": VIDEO_ID, "title": None, "duration": None},
                    {"id": "abcdefghijk", "title": "Parte 2"},
                ]
            },
            "https://www.youtube.com/playlist?list=PL12345",
        )
        self.assertEqual([item["available"] for item in result["items"]], [False, True])

    def test_formats(self):
        self.assertIn("bv*[height<=720]+ba/b[height<=720]", media._format("video", "720"))
        self.assertIn("bv*+ba/b", media._format("video", "best"))
        for rate in ("128", "192", "256", "320"):
            self.assertIn(rate + "K", media._format("audio", rate))
        for mode, quality in (("video", "720]/b"), ("audio", "best"), ("outro", "128")):
            with self.assertRaises(media.MediaError):
                media._format(mode, quality)

    def test_runtime_versions(self):
        with (
            patch.object(media.shutil, "which", side_effect=lambda name: name),
            patch.object(media.subprocess, "run") as run,
        ):
            run.side_effect = [Mock(stdout=b"deno 2.2.1"), Mock(stdout=b"v21.9.0")]
            self.assertIsNone(media._runtime())
            run.side_effect = [Mock(stdout=b"deno 2.2.1"), Mock(stdout=b"v22.0.0")]
            self.assertEqual(media._runtime(), "node")
            run.side_effect = [Mock(stdout=b"deno 2.3.0")]
            self.assertEqual(media._runtime(), "deno")

    def test_cancellation_without_output(self):
        event = threading.Event()
        timer = threading.Timer(0.2, event.set)
        timer.start()
        try:
            started = time.monotonic()
            with self.assertRaisesRegex(media.MediaError, "cancelado"):
                media._run(
                    [sys.executable, "-c", "import time; time.sleep(12)"],
                    timeout=15,
                    cancel=event,
                    progress=Mock(),
                )
            self.assertLess(time.monotonic() - started, 7)
        finally:
            timer.cancel()

    def test_tls_uses_local_trust_store_only_on_linux_when_present(self):
        for platform, cafile, enabled in (
            ("linux", __file__, True),
            ("linux", None, False),
            ("darwin", __file__, False),
        ):
            with (
                self.subTest(platform=platform, cafile=cafile),
                patch.object(media, "_yt_dlp", return_value=["yt-dlp"]),
                patch.object(media, "_runtime", return_value="node"),
                patch.object(media.sys, "platform", platform),
                patch.object(media.ssl, "get_default_verify_paths", return_value=Mock(cafile=cafile)),
            ):
                command = media._command()
                self.assertEqual("no-certifi" in command, enabled)
                self.assertNotIn("--no-check-certificates", command)
        self.assertIn("certificado", str(media._failure("[SSL: CERTIFICATE_VERIFY_FAILED]")))

    def test_errors_do_not_disclose_raw_output(self):
        cmd = [sys.executable, "-c", "import sys; sys.exit('private video https://private-url')"]
        with self.assertRaisesRegex(media.MediaError, "privado") as context:
            media._run(cmd, timeout=10)
        self.assertNotIn("private-url", str(context.exception))


class LocalIntegrationTests(unittest.TestCase):
    def test_yt_dlp_ffmpeg_and_ffprobe_offline(self):
        if not all(media.dependencies().values()):
            self.skipTest("Integração local requer yt-dlp, runtime JS, FFmpeg e ffprobe.")

        # Três faixas locais de um segundo, sem música nem conexão externa.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            formats = []
            for width, height in ((256, 144), (640, 360)):
                path = root / f"{height}.mp4"
                self.generate(f"testsrc2=size={width}x{height}:rate=8", "-c:v", "mpeg4", path)
                formats.append(
                    {
                        "format_id": f"v{height}",
                        "url": path.as_uri(),
                        "height": height,
                        "vcodec": "mpeg4",
                        "acodec": "none",
                    }
                )
            audio = root / "silent.m4a"
            self.generate("anullsrc=r=44100:cl=stereo", "-c:a", "aac", audio)
            formats.append({"format_id": "audio", "url": audio.as_uri(), "vcodec": "none", "acodec": "aac"})
            fixture = root / "sample.info.json"
            fixture.write_text(
                json.dumps(
                    {
                        "extractor": "test",
                        "extractor_key": "Test",
                        "id": VIDEO_ID,
                        "title": "Teste",
                        "duration": 1,
                        "formats": formats,
                    }
                ),
                encoding="utf-8",
            )
            run = media._run

            def local_run(cmd, *args, **kwargs):
                if "--" in cmd:
                    self.assertEqual(cmd[-2:], ["--", VIDEO_URL])
                    # Só a massa de testes construída acima pode usar URLs file://.
                    cmd = cmd[:-2] + ["--enable-file-urls", "--load-info-json", str(fixture)]
                return run(cmd, *args, **kwargs)

            with patch.object(media, "_run", side_effect=local_run):
                info = media.inspect_url(VIDEO_URL)
                self.assertEqual(info["items"][0]["heights"], [360, 144])
                for mode, quality, expected in (
                    ("video", "144", 144),
                    ("video", "best", 360),
                    ("audio", "192", 192000),
                ):
                    with self.subTest(mode=mode, quality=quality):
                        target = root / quality
                        target.mkdir()
                        events = []
                        path = media.download(
                            VIDEO_ID,
                            target,
                            mode,
                            quality,
                            lambda percent, _, log=events: log.append(percent),
                            threading.Event(),
                        )
                        self.assertEqual(events[-1], 100)
                        self.assertIn(94, events)
                        self.assertEqual(path.parent, target)
                        streams = self.streams(path)
                        if mode == "video":
                            self.assertEqual(path.suffix, ".mp4")
                            self.assertEqual(streams["video"]["height"], expected)
                            self.assertIn("audio", streams)
                        else:
                            self.assertEqual(path.suffix, ".mp3")
                            self.assertEqual(int(streams["audio"]["bit_rate"]), expected)
                            self.assertNotIn("video", streams)

    @staticmethod
    def generate(source, option, codec, path):
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                source,
                "-t",
                "1",
                option,
                codec,
                str(path),
            ],
            check=True,
            timeout=15,
        )

    @staticmethod
    def streams(path):
        data = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-of",
                "json",
                "-show_streams",
                str(path),
            ],
            timeout=15,
        )
        return {stream["codec_type"]: stream for stream in json.loads(data)["streams"]}
