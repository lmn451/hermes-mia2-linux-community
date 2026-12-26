"""Exercise only synthetic sysfs trees."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import emmc_health as health


class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.card = self.root / "block/mmcblk7"
        (self.card / "device").mkdir(parents=True)
        (self.card / "device/type").write_text("MMC\n")

    def test_health(self):
        (self.card / "device/life_time").write_text("0x01 0x09\n")
        (self.card / "device/pre_eol_info").write_text("0x02")
        (self.card / "ro").write_text("0")
        fs = self.root / "fs/ext4/dm-8"
        fs.mkdir(parents=True)
        (fs / "errors_count").write_text("3")
        result = health.measure(self.root, ext4="dm-8")
        self.assertEqual(result, dict(selection="ok", life_a="0-10% used", life_b="80-90% used",
                                      pre_eol="warning", read_only=False, ext4_errors=3))
        self.assertNotIn("mmcblk7", json.dumps(result))
        self.assertEqual(health.wear("0x0A"), "90-100% used")
        self.assertEqual(health.wear("0x0B"), "estimated lifetime exceeded")

    def test_unknown(self):
        (self.card / "device/life_time").write_text("0x00 0xff")
        (self.card / "device/pre_eol_info").write_text("0x00")
        (self.card / "stat").write_text("too short")
        with patch.object(health.time, "sleep") as sleep:
            result = health.measure(self.root, ext4="missing", seconds=1)
            sleep.assert_not_called()
        self.assertTrue(all(v is None for k, v in result.items() if k != "selection"))

    def test_selection(self):
        for suffix, kind in (("8", "SD"), ("7boot0", "MMC"), ("7p1", "MMC")):
            path = self.root / ("block/mmcblk" + suffix) / "device"
            path.mkdir(parents=True)
            (path / "type").write_text(kind)
        self.assertEqual(health.measure(self.root)["selection"], "ok")
        self.assertEqual(health.measure(self.root, "mmcblk8")["selection"], "unavailable")
        (self.root / "block/mmcblk8/device/type").write_text("MMC")
        self.assertEqual(health.measure(self.root)["selection"], "ambiguous")
        self.assertEqual(health.measure(self.root, "mmcblk7")["selection"], "ok")
        for bad in ("../block", "..", "/sys/block", "mmcblk0/.."):
            for fn in (health.disk_name, health.ext4_name):
                with self.assertRaises(argparse.ArgumentTypeError):
                    fn(bad)

    def test_write_counter(self):
        def write(value):
            (self.card / "stat").write_text(f"0 1 2 3 4 5 {value} 7 8 9 10")
        for end, expected, reset in [(12, 1024, False), (10, 0, False), (2, None, True)]:
            write(10)
            with patch.object(health.time, "sleep", side_effect=lambda _: write(end)):
                result = health.measure(self.root, seconds=1)
            self.assertEqual(result["host_write_bytes"], expected)
            self.assertEqual(result["counter_reset"], reset)


if __name__ == "__main__":
    unittest.main()
