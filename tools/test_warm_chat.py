"""Check launcher decisions on a mock user runtime. No subprocess is started."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import warm_chat as w


class LauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.chat = root / "chat"
        self.sock = self.chat / "socket"
        for context in (
            patch.multiple(w, APP="pi-warm", HOME=root, UID=10000, RUNTIME=root,
                           ROOT=self.chat, SOCKET=self.sock, CONFIG=self.chat / "config"),
            patch.object(w.sys, "argv", ["warm_chat.py", "pi", "status"]),
            patch.object(w.os, "umask", return_value=0o077),
            patch.object(w, "private"),
            patch.object(w.sp, "call", side_effect=AssertionError("unexpected launch")),
            patch.object(w.sp, "run", side_effect=AssertionError("unexpected query")),
            patch("builtins.print"),
        ):
            context.start()
            self.addCleanup(context.stop)

    def test_status_without_session(self):
        w.main()
        self.assertFalse(self.chat.exists())

    def test_socket_must_be_a_socket(self):
        self.chat.mkdir()
        self.sock.touch()
        with self.assertRaisesRegex(SystemExit, "Unexpected socket"):
            w.main()

    def test_attached_client_is_left_alone(self):
        self.chat.mkdir()
        self.sock.touch()
        import stat
        with patch.object(w.sys, "argv", ["warm_chat.py", "pi"]), \
             patch.object(Path, "cwd", return_value=w.HOME), \
             patch.object(w.sys, "stdin", Mock()), patch.object(w.sys, "stdout", Mock()), \
             patch.dict(os.environ, {}, clear=True), \
             patch.object(Path, "lstat", return_value=Mock(st_mode=stat.S_IFSOCK, st_uid=w.UID)), \
             patch.object(w.sp, "run", return_value=Mock(returncode=0, stdout="pi-warm:1:1\n")):
            with self.assertRaisesRegex(SystemExit, "Already attached"):
                w.main()

    def test_non_interactive_fails(self):
        with patch.object(w.sys, "argv", ["warm_chat.py", "pi"]), \
             patch.object(w.sys, "stdin", Mock(isatty=lambda: False)):
            with self.assertRaisesRegex(SystemExit, "interactive"):
                w.main()


if __name__ == "__main__":
    unittest.main()
