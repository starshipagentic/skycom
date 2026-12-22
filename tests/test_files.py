import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skycom import files
from skycom.structured_chrome import Chrome


class FilesystemEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "Local State").write_text(json.dumps(
            {"profile": {"info_cache": {"Default": {"name": "Travis"}, "Profile 1": {"name": "Work"}}}}))
        for directory in ("Default", "Profile 1"):
            (self.root / directory).mkdir()
            connection = sqlite3.connect(self.root / directory / "History")
            connection.execute("""create table downloads(
                id integer primary key, target_path text, current_path text,
                state integer, start_time integer, total_bytes integer)""")
            connection.commit()
            connection.close()

    def tearDown(self):
        self.temp.cleanup()

    def record(self, profile, name, unix_time, state=1):
        connection = sqlite3.connect(self.root / profile / "History")
        connection.execute("insert into downloads(id,target_path,current_path,state,start_time,total_bytes) "
                           "values(null,?,?,?,?,?)",
                           (str(self.root / name), str(self.root / name), state,
                            int((unix_time + files.CHROME_EPOCH_OFFSET) * 1_000_000), 1234))
        connection.commit()
        connection.close()

    def test_downloads_are_read_from_chrome_history_without_touching_the_folder(self):
        self.record("Default", "invoice (1).pdf", 1000)
        rows = files.chrome_downloads(profile="Travis", root=self.root)
        self.assertEqual([row["name"] for row in rows], ["invoice (1).pdf"])
        self.assertEqual(rows[0]["state"], "complete")
        self.assertEqual(rows[0]["bytes"], 1234)

    def test_since_filters_older_downloads_and_labels_are_scoped(self):
        self.record("Default", "old.pdf", 1000)
        self.record("Default", "new.pdf", 2000)
        self.record("Profile 1", "other.pdf", 2000)
        self.assertEqual([row["name"] for row in files.chrome_downloads(profile="Travis", since=1500, root=self.root)],
                         ["new.pdf"])
        self.assertEqual(sorted(row["name"] for row in files.chrome_downloads(root=self.root)),
                         ["new.pdf", "old.pdf", "other.pdf"])
        self.assertEqual(files.chrome_downloads(profile="Missing", root=self.root), [])

    def test_history_path_with_spaces_is_read(self):
        spaced = Path(self.temp.name) / "Application Support" / "Chrome"
        (spaced / "Default").mkdir(parents=True)
        (spaced / "Local State").write_text(json.dumps({"profile": {"info_cache": {"Default": {"name": "Travis"}}}}))
        connection = sqlite3.connect(spaced / "Default" / "History")
        connection.execute("create table downloads(id integer primary key, target_path text, "
                           "current_path text, state integer, start_time integer, total_bytes integer)")
        connection.execute("insert into downloads values(null,'/x/a b.pdf','',1,?,7)",
                           (int((1000 + files.CHROME_EPOCH_OFFSET) * 1_000_000),))
        connection.commit()
        connection.close()
        self.assertEqual([row["name"] for row in files.chrome_downloads(profile="Travis", root=spaced)],
                         ["a b.pdf"])

    def test_consent_folders_are_refused_before_anything_is_listed(self):
        home = Path.home()
        for name in ("Downloads", "Music", "Documents"):
            self.assertTrue(files.protected(home / name))
            with self.assertRaisesRegex(ValueError, "consent-protected"):
                files.recent(home / name)
        self.assertFalse(files.protected(self.root))

    def test_recent_lists_one_level_and_respects_since(self):
        (self.root / "a.txt").write_text("a")
        (self.root / "b.txt").write_text("b")
        (self.root / "nested").mkdir()
        files.os.utime(self.root / "a.txt", (1000, 1000))
        rows = files.recent(self.root, since=1500)
        names = [row["name"] for row in rows]
        self.assertIn("b.txt", names)
        self.assertNotIn("a.txt", names)
        self.assertNotIn("nested", names)

    def test_settle_polls_until_the_page_changes_then_reports_elapsed(self):
        bridge = Chrome.__new__(Chrome)
        signatures = iter(['a', 'a', 'a', 'b'])
        bridge.js = lambda expression, enforce_origin=True: next(signatures)
        elapsed = bridge.settle('a', timeout=2.0, interval=0.05)
        self.assertIsNotNone(elapsed)
        self.assertIsInstance(elapsed, int)

    def test_settle_gives_up_without_an_infinite_loop(self):
        bridge = Chrome.__new__(Chrome)
        bridge.js = lambda expression, enforce_origin=True: 'same'
        self.assertIsNone(bridge.settle('same', timeout=0.3, interval=0.05))

    def test_chrome_observation_marks_only_unseen_downloads_as_new(self):
        bridge = Chrome.__new__(Chrome)
        bridge.profile, bridge.started, bridge.download_ids = "Travis", 0.0, set()
        first = [{"id": 1, "name": "one.pdf", "state": "complete"}]
        second = [{"id": 1, "name": "one.pdf", "state": "complete"},
                  {"id": 2, "name": "two.pdf", "state": "complete"}]
        with patch.object(files, "chrome_downloads", return_value=first):
            self.assertEqual([(row["name"], row["new"]) for row in bridge.download_evidence()],
                             [("one.pdf", True)])
        with patch.object(files, "chrome_downloads", return_value=second):
            self.assertEqual([(row["name"], row["new"]) for row in bridge.download_evidence()],
                             [("one.pdf", False), ("two.pdf", True)])


if __name__ == "__main__":
    unittest.main()
