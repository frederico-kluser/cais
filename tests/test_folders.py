"""Diretórios de vídeos do usuário e histórico das versões anteriores."""

import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cais import __main__ as cli
from cais.jobs import Jobs, safe_stem


class FolderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.object(cli.sys, "platform", "linux"))
        self.run = self.enterContext(patch.object(cli.subprocess, "run"))

    def test_linux_respects_desktop_configuration(self):
        folder = self.home / "Meus vídeos"
        self.run.return_value.stdout = str(folder) + "\n"
        self.assertEqual(cli.default_folder(), folder)
        self.assertEqual(self.run.call_args.args[0], ["xdg-user-dir", "VIDEOS"])

    def test_linux_without_configured_videos_folder(self):
        for output in ("", "relative", str(self.home)):
            self.run.return_value.stdout = output
            self.assertEqual(cli.default_folder(), self.home / "Videos")
        (self.home / "Vídeos").mkdir()
        for failure in (FileNotFoundError(), subprocess.TimeoutExpired("xdg-user-dir", 3)):
            self.run.side_effect = failure
            self.assertEqual(cli.default_folder(), self.home / "Vídeos")

    def test_other_platforms_keep_existing_default(self):
        with patch.object(cli.sys, "platform", "darwin"):
            self.assertEqual(cli.default_folder(), self.home / "Downloads" / "Cais")
        self.run.assert_not_called()

    def test_normalized_playlist_names_are_stable(self):
        self.assertEqual(safe_stem("Ac\x00\u0327a\u0303o"), "Ação")
        self.assertEqual(safe_stem("..." + " " * 200 + "Aula 1"), "Aula 1")
        for title in ("CON." + "a" * 200, "Vídeos" * 80, " . / .. "):
            name = safe_stem(title)
            self.assertTrue(name)
            self.assertLessEqual(len(name.encode()), 160)
            self.assertEqual(safe_stem(name), name)

    def test_explicit_folder_overrides_environment_and_xdg(self):
        for args, expected in (([], "ambiente"), (["--dir", str(self.home / "escolhida")], "escolhida")):
            with (
                patch.dict(cli.os.environ, {"CAIS_DIR": str(self.home / "ambiente")}),
                patch.object(cli.sys, "argv", ["cais", *args]),
                patch.object(cli.signal, "signal"),
                patch.object(cli, "CaisServer") as server,
                patch("builtins.print"),
            ):
                cli.main()
                self.assertEqual(server.call_args.args[0], self.home / expected)
        self.run.assert_not_called()

    def test_old_history_remains_readable_after_upgrade_and_restart(self):
        path = self.home / "01 - Antigo.mp4"
        path.write_bytes(b"video")
        connection = sqlite3.connect(self.home / ".cais.sqlite3")
        with connection:
            connection.execute("""CREATE TABLE jobs (
                id TEXT PRIMARY KEY, video TEXT, title TEXT, author TEXT,
                mode TEXT, quality TEXT, prefix TEXT, status TEXT, note TEXT,
                filename TEXT, size INTEGER, ended INTEGER)""")
            connection.execute(
                "INSERT INTO jobs (id, status, filename) VALUES ('old', 'done', ?)", (path.name,)
            )
        connection.close()
        for _ in range(2):
            jobs = Jobs(self.home)
            try:
                self.assertEqual(jobs.file("old"), path)
                self.assertEqual(jobs.state()["history"][0]["subfolder"], "")
            finally:
                jobs.close()
