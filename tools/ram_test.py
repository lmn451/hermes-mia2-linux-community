"""Give one foreground test command a private Linux tmpfs scratch directory.

Run as the test user. The command keeps its current directory and permissions.
Only tools honoring the temporary directory variables use this space. A tmpfs
can use swap. Do not leave background processes using this directory.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile


MiB = 1024 * 1024


def check_root(root, mounts, meminfo):
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError("Provide an absolute, canonical mount point without symlinks")
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.geteuid())
            or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX)):
        raise ValueError("Use a trusted private directory or a sticky shared mount")
    matches = []
    for line in mounts.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        location = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[1])
        if location == str(root):
            matches.append((fields[2], fields[3].split(",")))
    if len(matches) != 1 or matches[0][0] != "tmpfs" or "rw" not in matches[0][1]:
        raise ValueError("Expected a single writable tmpfs mount at the given path")
    if shutil.disk_usage(root).free < 512 * MiB:
        raise ValueError("Need at least 512 MiB free on tmpfs")
    available = re.search(r"^MemAvailable:\s+(\d+)\s+kB$", meminfo, re.M)
    if not available or int(available[1]) < 1024 * 1024:
        raise ValueError("Need at least 1 GiB of available memory")
    return info.st_dev


def run(root, command):
    device = check_root(root, Path("/proc/self/mounts").read_text(errors="surrogateescape"),
                        Path("/proc/meminfo").read_text())
    with tempfile.TemporaryDirectory(prefix="test-", dir=str(root)) as name:
        info = os.lstat(name)
        if (info.st_dev != device or info.st_uid != os.geteuid()
                or not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError("Scratch directory failed privacy or device check")
        env = dict(os.environ, TMPDIR=name, TMP=name, TEMP=name, SQLITE_TMPDIR=name,
                   PYTHONDONTWRITEBYTECODE="1")
        env.pop("HERMES_SCRATCH_DIR", None)
        env.pop("PYTHONPYCACHEPREFIX", None)
        rc = subprocess.call(command, env=env)
        return rc if rc >= 0 else 128 - rc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tmpfs", type=Path, default=Path("/tmp"),
                        help="Existing Linux tmpfs mount point (default /tmp)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command and arguments")
    args = parser.parse_args(argv)
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command or not command[0]:
        parser.error("Provide a foreground test command after --")
    try:
        return run(args.tmpfs, command)
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
