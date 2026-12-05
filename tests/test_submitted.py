import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import autorun, sheet, vault, web


class Submitted(unittest.TestCase):
    """The submitted flag: stored locally, skipped by Rebuild all and auto-run, sheet change only queued (never written)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = mock.patch.object(vault, "OUT", Path(self.tmp.name))
        self.out.start()
        (vault.ddir("a.com") / "claims.json").write_text('{"claims": []}', encoding="utf-8")
        self.queued = []
        self.patches = [mock.patch.object(sheet, "enabled", lambda: True),
                        mock.patch.object(sheet, "propose", lambda d, f, by, why="": self.queued.append((d, f)) or {"id": "x"}),
                        mock.patch.object(sheet, "write", side_effect=AssertionError("must never write directly"))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches + [self.out]:
            p.stop()
        self.tmp.cleanup()

    def test_flag_skips_rebuild_and_autorun_and_queues_sheet(self):
        self.assertEqual(web.rebuild_targets(), ["a.com"])
        with mock.patch.object(web, "utcnow", lambda: "2026-12-06T07:20:00+00:00"):
            r = web.set_submitted("a.com", True)
        self.assertEqual(r["at"], "2026-12-06T07:20:00+00:00")
        self.assertIn("queued", r["sheet"])
        self.assertEqual(self.queued[-1], ("a.com", {"Submitted at (WIB)": "2026-12-06 14:20"}))  # UTC+7
        self.assertEqual(web.rebuild_targets(), [])
        self.assertTrue(autorun.is_done("a.com"))

        r = web.set_submitted("a.com", False)
        self.assertNotIn("at", r)
        self.assertEqual(self.queued[-1], ("a.com", {"Submitted at (WIB)": ""}))  # unmark clears the cell
        self.assertEqual(web.rebuild_targets(), ["a.com"])

    def test_sheet_down_keeps_local_flag(self):
        with mock.patch.object(sheet, "propose", side_effect=RuntimeError("timeout")):
            r = web.set_submitted("a.com", True)
        self.assertIn("at", r)
        self.assertIn("not updated", r["sheet"])


if __name__ == "__main__":
    unittest.main()
