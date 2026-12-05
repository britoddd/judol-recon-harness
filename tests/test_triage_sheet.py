"""Triage over the team sheet: which rows are taken, and the Notes lock that stops two scanners repeating a row.
The fake sheet does compare-and-set like the real Apps Script (expected old value or a conflict)."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from harness import sheet, triage


class FakeSheet:
    def __init__(self, rows):
        self.r = {x["Domain"]: dict(x) for x in rows}
        self.before_write = None  # hook: lets a test slip in another scanner's write

    def rows(self, fresh=False):
        return [dict(x) for x in self.r.values()]

    def row(self, d, fresh=False):
        x = self.r.get(d)
        return dict(x) if x else None

    def write(self, d, ch, create):
        if self.before_write:
            self.before_write(), setattr(self, "before_write", None)
        for c in ch:
            if self.r[d].get(c["col"], "") != c["old"]:
                raise RuntimeError("conflict")
        for c in ch:
            self.r[d][c["col"]] = c["new"]
        return {"ok": True}


def ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(timespec="seconds")


ROWS = [
    {"Domain": "free.com", "Status": "To check", "Checked by": "", "Notes": "dari grup WA"},
    {"Domain": "blank.net", "Status": "", "Checked by": "", "Notes": ""},
    {"Domain": "done.com", "Status": "Confirmed judol", "Checked by": "", "Notes": ""},
    {"Domain": "claimed.com", "Status": "To check", "Checked by": "Teman", "Notes": ""},
    {"Domain": "triaged.com", "Status": "To check", "Checked by": "", "Notes": "⚑ TRIAGE 2026-12-05 by B: now 3"},
    {"Domain": "busy.com", "Status": "To check", "Checked by": "", "Notes": f"⚑ TRIAGE scanning by B since {ago(2)}"},
    {"Domain": "stale.com", "Status": "To check", "Checked by": "", "Notes": f"⚑ TRIAGE scanning by B since {ago(60)}"},
    {"Domain": "not a domain", "Status": "", "Checked by": "", "Notes": ""},
]


def fake_scan(d):
    return {"domain": d, "now": 4, "potential": 12, "verdict": "dig", "upside": [], "status": 200, "category": "judol"}


class T(unittest.TestCase):
    def setUp(self):
        self.s = FakeSheet(ROWS)
        self.p = [mock.patch.object(sheet, n, getattr(self.s, n)) for n in ("rows", "row", "write")]
        self.p += [mock.patch.object(sheet, "ME", "A"), mock.patch.object(triage, "_safe", mock.Mock(side_effect=fake_scan))]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_picks_free_rows_and_stale_locks(self):
        self.assertEqual(triage.sheet_domains(self.s.rows()), ["free.com", "blank.net", "stale.com"])

    def test_second_scanner_finds_nothing_left(self):
        rows = triage.run_sheet(workers=3)
        self.assertEqual(sorted(r["domain"] for r in rows), ["blank.net", "free.com", "stale.com"])
        notes = self.s.r["free.com"]["Notes"]
        self.assertTrue(notes.startswith("dari grup WA | ⚑ TRIAGE "), notes)  # human text kept, lock -> result
        self.assertIn("by A: now 4, potensi 12/20 -> dig", notes)
        self.assertNotIn("scanning", notes)
        with mock.patch.object(sheet, "ME", "B"):
            self.assertEqual(triage.run_sheet(workers=3), [])
        self.assertEqual(triage._safe.call_count, 3)  # every row scanned exactly once

    def test_lost_race_does_not_scan(self):
        def other():  # scanner B locks free.com between our read and our write
            self.s.r["free.com"]["Notes"] = f"⚑ TRIAGE scanning by B since {ago(0)}"
        self.s.before_write = other
        r = triage._locked("free.com")
        self.assertTrue(r["skipped"].startswith("lost the lock"))
        triage._safe.assert_not_called()
        self.assertIn("by B", self.s.r["free.com"]["Notes"])

    def test_failed_scan_releases_lock(self):
        triage._safe.side_effect = lambda d: {"domain": d, "error": "ConnectError: boom"}
        triage._locked("free.com")
        self.assertEqual(self.s.r["free.com"]["Notes"], "dari grup WA")  # others may retry it
        self.assertIn("free.com", triage.sheet_domains(self.s.rows()))


if __name__ == "__main__":
    unittest.main()
