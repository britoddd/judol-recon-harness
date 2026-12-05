"""Quick triage: scan() on canned pages (no network), upside rules, ranking."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import triage, vault

import test_follow_links as tf


class Net(tf.FakeNet):
    def __init__(self, *_a, **_k):
        super().__init__()

    def head(self, url, **kw):
        return self.get(url)


PAGES = {**tf.PAGES, "https://seed.asia/": tf.HOME}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = [mock.patch.object(vault, "OUT", Path(self.tmp.name)), mock.patch.object(triage, "Net", Net),
                  mock.patch.dict(tf.PAGES, PAGES),
                  # DNS / WHOIS / ASN stages talk to resolvers: keep the test offline
                  mock.patch.object(triage, "QUICK", ["liveness", "content", "altlinks", "payment", "trackers"])]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()
        self.tmp.cleanup()

    def test_scan_scores_guide_site_and_saves_artifact(self):
        r = triage.scan("seed.asia")
        self.assertTrue(r["alive"])
        self.assertEqual(r["category"], "judol")
        self.assertIn("EVID_KEYWORD", r["claims_now"])
        codes = [u["item_code"] for u in r["upside"]]
        self.assertIn("EVID_BASIC", codes)  # live judol: only the screenshot is missing
        self.assertIn("KLASTER_SIG1", codes)  # hreflang candidates only: weak lead
        self.assertGreater(r["potential"], r["now"])
        self.assertEqual(vault.load("seed.asia", "triage")["potential"], r["potential"])

    def test_dead_site_stops_after_liveness(self):
        r = triage.scan("dead.example")
        self.assertFalse(r["alive"])
        self.assertEqual((r["now"], r["potential"], r["verdict"]), (0, 0, "skip"))
        self.assertIsNone(vault.load("dead.example", "content"))

    def test_rank_and_table(self):
        rows = triage.run(["dead.example", "seed.asia"], workers=2)
        self.assertEqual([x["domain"] for x in rows], ["seed.asia", "dead.example"])
        self.assertIn("seed.asia", triage.table(rows))


if __name__ == "__main__":
    unittest.main()
