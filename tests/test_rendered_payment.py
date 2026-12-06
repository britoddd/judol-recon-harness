import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import claims as C
from harness import vault
from harness.stages.screenshots import rendered_payment

D = "contoh.test"
JS_PAGE = ("<html><body><div id='app'><div class='card'><p>Bank: BCA</p><p>No. Rek: 7390 1188 42</p>"
           "<p>A/N: Sinar Jaya</p></div><script>var x = 'BRI 1111222233';</script></div></body></html>")


class RenderedPayment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(vault, "OUT", Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_extracts_and_saves_text(self):
        r = rendered_payment(D, "deposit", "https://contoh.test/deposit", JS_PAGE)
        self.assertEqual([(b["provider"], b["number"], b["owner"]) for b in r["bank"]], [("BCA", "7390118842", "Sinar Jaya")])
        saved = (Path(self.tmp.name) / D / r["raw"]).read_text(encoding="utf-8")
        self.assertIn("No. Rek: 7390 1188 42", saved)
        self.assertNotIn("1111222233", saved)  # script text is not visible text

    def test_nothing_found(self):
        self.assertIsNone(rendered_payment(D, "home", "https://contoh.test/", "<p>Slot gacor</p>"))
        self.assertFalse((Path(self.tmp.name) / D / "raw").exists())

    def test_merge_into_payments_without_dup(self):
        r = rendered_payment(D, "deposit", "https://contoh.test/deposit", JS_PAGE)
        A = {"payment": {"bank": [{"provider": "BNI", "number": "5550001112", "owner": "X"}]}, "classify": {},
             "screenshots": {"rendered_payment": [r, r, {"name": "guide", "url": "u", "error": "Timeout"}]}}
        p = C.payments(A)
        self.assertEqual([b["number"] for b in p["bank"]], ["5550001112", "7390118842"])
        self.assertTrue(p["bank"][1]["source"].startswith("rendered DOM"))
        self.assertEqual(p["bank"][1]["url"], "https://contoh.test/deposit")


if __name__ == "__main__":
    unittest.main()
