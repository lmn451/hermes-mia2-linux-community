"""Read Linux MMC health estimates and optional host writes without probing media.

The lifetime fields are wear estimates in ten-percent bands. They cannot
predict a failure date. PRE_EOL_INFO describes the reserve block pool.
Missing, unreadable and malformed measurements appear as JSON null.
"""
import argparse
import json
from pathlib import Path
import re
import time


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def disk_name(value):
    if not re.fullmatch(r"mmcblk[0-9]+", value):
        raise argparse.ArgumentTypeError("expected a whole MMC disk name")
    return value


def ext4_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
        raise argparse.ArgumentTypeError("expected an ext4 sysfs name")
    return value


def number(text):
    if re.fullmatch(r"[0-9]{1,20}", text):
        return int(text)
    return None


def wear(token):
    if not re.fullmatch(r"0[xX][0-9a-fA-F]{2}", token):
        return None
    value = int(token, 16)
    if 1 <= value <= 10:
        return f"{(value-1)*10}-{value*10}% used"
    if value == 11:
        return "estimated lifetime exceeded"
    return None


def sectors(disk):
    # Linux block statistics count 512-byte sectors, independent of block size.
    fields = read(disk / "stat").split()
    return number(fields[6]) if len(fields) >= 7 else None


def measure(sysfs, disk=None, ext4=None, seconds=None):
    block = sysfs / "block"
    if disk is None:
        candidates = [p for p in block.glob("mmcblk*")
                      if re.fullmatch(r"mmcblk[0-9]+", p.name)]
    else:
        candidates = [block / disk_name(disk)]
    cards = [p for p in candidates if read(p / "device/type") == "MMC"]
    out = {"selection": "unavailable" if not cards else "ambiguous",
           "life_a": None, "life_b": None, "pre_eol": None, "read_only": None}
    if ext4 is not None:
        # The caller selects the filesystem separately (e.g. a mapped root).
        out["ext4_errors"] = number(read(sysfs / "fs/ext4" / ext4_name(ext4) / "errors_count"))
    if seconds is not None:
        out.update(elapsed_s=None, host_write_bytes=None, counter_reset=None)
    if len(cards) != 1:
        return out
    card = cards[0]
    out["selection"] = "ok"
    values = read(card / "device/life_time").split()
    if len(values) == 2:
        out["life_a"], out["life_b"] = map(wear, values)
    out["pre_eol"] = {"0x01": "normal", "0x02": "warning", "0x03": "urgent"}.get(
        read(card / "device/pre_eol_info").lower())
    out["read_only"] = {"0": False, "1": True}.get(read(card / "ro"))
    if seconds is not None:
        before = sectors(card)
        if before is not None:
            start = time.monotonic()
            time.sleep(seconds)
            after = sectors(card)
            out["elapsed_s"] = round(time.monotonic() - start, 3)
            if after is not None and read(card / "device/type") == "MMC":
                out["counter_reset"] = after < before
                if after >= before:
                    out["host_write_bytes"] = (after - before) * 512
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disk", type=disk_name, help="whole disk, default is the only MMC disk")
    parser.add_argument("--ext4", type=ext4_name, help="optional directory name under /sys/fs/ext4")
    parser.add_argument("--seconds", type=int, help="sample total host writes over 1–3600 seconds")
    args = parser.parse_args()
    if args.seconds is not None and not 1 <= args.seconds <= 3600:
        parser.error("--seconds must be between 1 and 3600")
    print(json.dumps(measure(Path("/sys"), args.disk, args.ext4, args.seconds), sort_keys=True))


if __name__ == "__main__":
    main()
