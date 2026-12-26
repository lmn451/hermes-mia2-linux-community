"""Local checks with synthetic Linux mount and memory information."""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import ram_test
else:
    import ram_test


class ScratchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "shared space"
        self.root.mkdir(mode=0o700)
        self.mounts = "tmpfs {} tmpfs rw,nodev 0 0\n".format(
            str(self.root).replace(" ", r"\040"))
        self.memory = "MemAvailable: 1048576 kB\n"
        mock = patch.object(ram_test.shutil, "disk_usage")
        self.addCleanup(mock.stop)
        self.usage = mock.start()
        self.usage.return_value.free = 512 * ram_test.MiB

    def check(self):
        return ram_test.check_root(self.root, self.mounts, self.memory)

    def test_mount_and_memory(self):
        self.assertEqual(self.check(), self.root.stat().st_dev)
        for mounts in ("", self.mounts * 2, self.mounts.replace("rw,", "ro,"),
                       self.mounts.replace("tmpfs", "ext4")):
            with self.assertRaises(ValueError):
                ram_test.check_root(self.root, mounts, self.memory)
        self.memory = "MemAvailable: 1048575 kB\n"
        with self.assertRaises(ValueError):
            self.check()
        self.memory = "MemAvailable: 1048576 kB\n"
        self.usage.return_value.free -= 1
        with self.assertRaises(ValueError):
            self.check()

    def test_unsafe_paths(self):
        alias = self.root.parent / "link"
        alias.symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "canonical"):
            ram_test.check_root(alias, self.mounts, self.memory)
        self.root.chmod(0o777)
        with self.assertRaisesRegex(ValueError, "sticky"):
            self.check()
        self.root.chmod(0o1777)
        self.check()

    def test_child_arguments_private_scratch_and_cleanup(self):
        script = """
import os, sys, tempfile, stat
p = tempfile.gettempdir()
assert all(os.environ[k] == p for k in ('TMP', 'TMPDIR', 'TEMP', 'SQLITE_TMPDIR'))
assert stat.S_IMODE(os.stat(p).st_mode) == 0o700
assert sys.argv[1:] == ['--flag', 'two words', '', '$HOME', ';']
assert 'HERMES_SCRATCH_DIR' not in os.environ
assert 'PYTHONPYCACHEPREFIX' not in os.environ
with open(os.path.join(p, 'temporary'), 'w') as out:
    out.write('example')
sys.exit(27)
"""
        with patch.object(Path, "read_text", side_effect=[self.mounts, self.memory]), \
                patch.dict(os.environ, HERMES_SCRATCH_DIR="old", PYTHONPYCACHEPREFIX="old"):
            code = ram_test.main(["--tmpfs", str(self.root), "--", sys.executable,
                                  "-B", "-c", script, "--flag", "two words", "", "$HOME", ";"])
            self.assertEqual(code, 27)
            self.assertEqual(os.environ["HERMES_SCRATCH_DIR"], "old")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rejection_before_child(self):
        with patch.object(Path, "read_text", side_effect=["", self.memory]), \
                patch.object(ram_test.subprocess, "call") as call:
            with self.assertRaises(ValueError):
                ram_test.run(self.root, ["ignored"])
            call.assert_not_called()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ram_test.main(["--"])


if __name__ == "__main__":
    unittest.main()
