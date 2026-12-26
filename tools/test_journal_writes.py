import unittest
from journal_writes import active_mapping


class Mappings(unittest.TestCase):
    def test_exclude_archived_and_anonymous(self):
        maps = ("a1-b1 rw-s 0 00:00 1 /system.journal\nFilePmdMapped: 4096 kB\n"
                "b1-c1 rw-s 0 00:00 1 /system@old.journal\nFilePmdMapped: 8192 kB\n"
                "c1-d1 rw-p 0 00:00 0\nFilePmdMapped: 2048 kB\n"
                "d1-e1 rw-s 0 00:00 2 /user.journal\nFilePmdMapped: 2048 kB\n")
        self.assertEqual(active_mapping(maps), 6144)

    def test_missing_is_distinct_from_zero(self):
        self.assertIsNone(active_mapping(""))
        self.assertEqual(active_mapping("a1-b1 rw-s 0 00:00 1 /system.journal\nFilePmdMapped: 0 kB\n"), 0)
