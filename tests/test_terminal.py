"""Comando youtube, seleção de pasta e ciclo de vida do servidor."""

import errno
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, call, patch

from cais import __main__ as cli
from cais import terminal
from cais.server import CaisServer


class TerminalTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.base = Path(directory).resolve()
        self.folder = self.base / "Vídeos de teste"
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch.object(cli.signal, "signal"))
        self.enterContext(patch.dict(os.environ, {"CAIS_DIR": str(self.folder), "CAIS_CONTAINER": "1"}))

    def test_enter_accepts_default_and_creates_folder(self):
        with patch("builtins.input", return_value=""):
            self.assertEqual(terminal.choose_folder(self.folder), self.folder)
        self.assertTrue(self.folder.is_dir())

    def test_window_can_be_cancelled_and_reopened(self):
        with (
            patch("builtins.input", side_effect=["?", "?"]),
            patch.object(terminal, "browse_folder", side_effect=["", str(self.folder)]),
        ):
            self.assertEqual(terminal.choose_folder(self.base), self.folder)

    def test_retries_files_and_handles_spaces(self):
        file = self.base / "arquivo"
        file.touch()
        with patch("builtins.input", side_effect=[str(file), f'"{self.folder}"']):
            self.assertEqual(terminal.choose_folder(self.base), self.folder)

    def test_terminal_prompts_even_with_environment_and_stays_local(self):
        with (
            patch.object(cli, "choose_folder", return_value=self.base) as choose,
            patch.object(cli, "CaisServer") as server,
        ):
            cli.main([], terminal=True)
            choose.assert_called_once_with(self.folder)
            server.assert_called_once_with(self.base, 8765, False)

    def test_folder_argument_skips_prompt_and_disables_browser_on_request(self):
        for path in ([str(self.base)], ["--dir", str(self.base)]):
            with (
                patch.object(cli, "CaisServer") as server,
                patch.object(cli, "choose_folder") as choose,
                patch.object(cli.threading, "Timer") as timer,
            ):
                cli.main([*path, "--sem-navegador"], terminal=True, open_browser=True)
                choose.assert_not_called()
                timer.assert_not_called()
                server.assert_called_once_with(self.base, 8765, False)

    def test_busy_ports_and_interrupt(self):
        busy = OSError(errno.EADDRINUSE, "ocupada")
        instance = MagicMock(server_port=9080)
        instance.serve_forever.side_effect = KeyboardInterrupt
        with (
            patch.object(cli, "CaisServer", side_effect=[busy, busy, instance]) as server,
            patch.object(cli.threading, "Timer") as timer,
        ):
            cli.main([str(self.base)], terminal=True, open_browser=True)
            self.assertEqual(server.call_args_list, [call(self.base, p, False) for p in (8765, 8766, 0)])
            timer.assert_called_once_with(0.5, cli.webbrowser.open, args=("http://localhost:9080",))
            timer.return_value.start.assert_called_once()
            timer.return_value.cancel.assert_called_once()
            instance.__exit__.assert_called_once()

    def test_explicit_port_and_folder_errors_do_not_trigger_retry(self):
        for port, exc in ((9001, OSError(errno.EADDRINUSE, "ocupada")), (None, PermissionError())):
            with patch.object(cli, "CaisServer", side_effect=exc) as server, self.assertRaises(OSError):
                cli.start_server(self.base, port, True)
            server.assert_called_once_with(self.base, port or 8765, False)

    @unittest.skipUnless(os.name == "posix", "Requer flock")
    def test_only_one_server_per_folder_and_reuse_after_shutdown(self):
        with patch("cais.server.media.dependencies", return_value={}):
            with CaisServer(self.folder, 0), CaisServer(self.base, 0):
                with self.assertRaisesRegex(OSError, "já está usando"):
                    CaisServer(self.folder, 0)
            with CaisServer(self.folder, 0) as restarted:
                self.assertEqual(restarted.jobs.folder, self.folder)


if __name__ == "__main__":
    unittest.main()
