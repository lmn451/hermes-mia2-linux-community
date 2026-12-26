"""Compare journald write accounting, active file mappings and MMC writes."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

from emmc_health import disk_name, measure


def active_mapping(text):
    total = 0
    matched = False
    for region in re.split(r"(?m)^(?=[a-f0-9]+-[a-f0-9]+ )", text):
        header = region.split("\n", 1)[0]
        if not header.endswith(".journal") or "@" in header:
            continue
        pm = re.search(r"^FilePmdMapped:\s+(\d+) kB$", region, re.M)
        if pm:
            total += int(pm[1])
            matched = True
    return total if matched else None


def snapshot():
    pid = int(subprocess.check_output(
        ["systemctl", "show", "systemd-journald", "-p", "MainPID", "--value"],
        timeout=5, text=True))
    if pid <= 1:
        raise RuntimeError("journal daemon unavailable")
    proc = Path("/proc") / str(pid)
    identity = (pid, (proc / "stat").read_text().rsplit(")", 1)[1].split()[19])
    writes = int(dict(row.split(": ") for row in (proc / "io").read_text().splitlines())["write_bytes"])
    mapped = active_mapping((proc / "smaps").read_text(errors="replace"))
    return identity, writes, mapped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=75)
    parser.add_argument("--disk", type=disk_name)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 3600:
        parser.error("Choose 1–3600 seconds")
    try:
        start = time.monotonic()
        first, writes, before = snapshot()
        disk = measure(Path("/sys"), disk=args.disk)
        if disk["selection"] == "ok":
            disk = measure(Path("/sys"), disk=args.disk, seconds=args.seconds)
        if disk.get("elapsed_s") is None:
            time.sleep(args.seconds)
        last, end, after = snapshot()
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError, IndexError):
        parser.error("Cannot read systemd-journald metadata. Check permissions and service state.")
    if first != last or end < writes:
        parser.error("The journal daemon or its accounting changed. Repeat the sample.")
    print(json.dumps(dict(elapsed_s=round(time.monotonic() - start, 2),
                          journal_write_bytes=end - writes,
                          file_pmd_mapped_kib=[before, after],
                          mmc_write_bytes=disk.get("host_write_bytes"))))


if __name__ == "__main__":
    main()
