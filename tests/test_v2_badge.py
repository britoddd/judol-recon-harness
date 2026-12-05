"""v2 badge: which seeds the UI marks as analysed by the follow-the-gambling-links harness."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import vault, web
from harness.stages import HARNESS_VERSION, Ctx, run_stage


class T(unittest.TestCase):
    def test_harness_version(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(vault, "OUT", Path(t)):
            self.assertIsNone(web.harness_v("new.com"))  # not analysed: no badge
            vault.save("old.com", "content", {"keywords": ["slot gacor"], "judol_like": True})
            self.assertEqual(web.harness_v("old.com"), 1)
            vault.save("pr4.com", "content", {"rule_category": None})  # v2 stage output from before the stamp
            self.assertEqual(web.harness_v("pr4.com"), 2)
            vault.save("liveness.com", "liveness", {"get": {"status": 429}})
            run_stage(Ctx("liveness.com", {}, None), "content")  # skipped (429) but run by this harness: stamped
            self.assertEqual(vault.load("liveness.com", "content")["harness_version"], HARNESS_VERSION)
            self.assertEqual(web.harness_v("liveness.com"), 2)


if __name__ == "__main__":
    unittest.main()
