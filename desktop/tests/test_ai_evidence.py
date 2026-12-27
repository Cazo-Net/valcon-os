"""Run without a model, QEMU or a desktop."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ai_evidence


class EvidenceTest(unittest.TestCase):
    def test_exit_codes(self):
        for values, expected in [([], 2), ([True], 0), ([True, True], 0),
                                 ([True, None], 2), ([None], 2), ([False], 1),
                                 ([None, False], 1), (["yes"], 2)]:
            with self.subTest(values=values):
                checks = [{"passed": value} for value in values]
                self.assertEqual(ai_evidence.exit_status(checks), expected)

    def test_start_invalidates_previous_success(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for look_only in (False, True):
                ai_evidence.save(folder, [{"passed": True}])
                ai_evidence.begin(folder, look_only)
                entries = json.loads((folder / "results.json").read_text())
                self.assertEqual(ai_evidence.exit_status(entries), 2)
                self.assertEqual("appearance only" in entries[0]["detail"], look_only)

    def test_write_failure_keeps_incomplete_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            ai_evidence.begin(folder, False)
            with patch("ai_evidence.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    ai_evidence.save(folder, [{"passed": True}])
            self.assertEqual(list(folder.iterdir()), [folder / "results.json"])
            self.assertIsNone(json.loads((folder / "results.json").read_text())[0]["passed"])


if __name__ == "__main__":
    unittest.main()
