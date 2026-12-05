"""Score guide: what to fill / run to raise a seed's estimate, from the same rules as claims.derive()."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from harness import claims as C
from harness import vault

D = "seed.asia"


def seed(**over):
    art = {
        "liveness": {"alive": True, "get": {"status": 200}},
        "dns": {"A": ["1.2.3.4"]}, "archive": {"asn": [{"asn": "AS1", "name": "x"}]},
        "whois": {"registrar": "R"}, "fingerprint": {"server": "nginx"},
        "content": {"keywords": ["slot gacor", "deposit", "rtp"], "has_deposit": True, "judol_like": True,
                    "rule_category": "judol", "placement": "main"},
        "screenshots": {"shots": [{"name": "home", "kind": "viewport", "file": "x.png"}]},
        "payment": {"bank": [{"provider": "BCA", "number": "1234567890", "owner": None}],
                    "ewallet": [{"provider": "DANA", "number": "081234567890", "owner": "Budi"}], "qris_nmid": [], "va": [],
                    "extras": {"min_deposit": "Minimal deposit Rp 10.000"}},
        "classify": {"ai_used": "deepseek"},
        "cluster": {"approved": False, "candidates": {"other.xyz": ["vault:GTM-AAAA"], "x.de": ["hreflang"]}},
    }
    art.update(over)
    for k, v in art.items():
        vault.save(D, k, v)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(vault, "OUT", Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def todo(self, g):
        return {c: x for x in g["todo"] for c in x["codes"]}

    def test_guide_lists_fillable_items_and_reachable_score(self):
        seed()
        g = C.guide(D, {"seed_domain": D})
        t = self.todo(g)
        self.assertEqual(t["PAY_MAP"]["go"], {"field": "payment_gateway"})  # 2 instrument kinds, no gateway yet
        self.assertIn("chat", t["PAY_BANK"]["go"])  # number shown without owner: check by hand
        self.assertNotIn("PAY_EWALLET", t)  # already claimed (number + owner)
        self.assertEqual(t["KLASTER_SIG2"]["go"], {"run": 1})
        self.assertTrue(t["KLASTER_SIG2"]["likely"])  # a vault tracker match is a strong lead
        self.assertEqual(t["ACT_TICKET"]["go"], {"field": "ticket_ref_ids"})
        self.assertIn("PAY_EWALLET", [c["code"] for c in g["claimed"]])
        self.assertGreater(g["reachable"], g["now"])
        self.assertLessEqual(g["reachable"], 20)
        self.assertEqual(g["warn"], [])
        # filling the gateway moves PAY_MAP from todo to claimed (same rules as claims.json)
        g2 = C.guide(D, {"seed_domain": D, "payment_gateway": "Xendit"})
        self.assertNotIn("PAY_MAP", self.todo(g2))
        self.assertEqual(g2["now"], g["now"] + 4)
        seed(payment={"bank": [{"provider": "BCA", "number": "1234567890", "owner": "A"}],
                      "ewallet": [{"provider": "DANA", "number": "081234567890", "owner": "B"}]})  # no min deposit / hours
        self.assertFalse(self.todo(C.guide(D, {"seed_domain": D}))["PAY_MAP"]["likely"])  # filling the gateway alone is not enough

    def test_warnings_and_skipped_codes(self):
        seed(liveness={"alive": False, "get": {"status": 429}}, classify={})
        g = C.guide(D, {"seed_domain": D, "found_at": (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()})
        self.assertEqual(g["todo"], [])  # nothing to fill on a site that is not live
        self.assertTrue(any("not live" in w for w in g["warn"]))
        self.assertTrue(any("DeepSeek" in w for w in g["warn"]))
        self.assertTrue(any("24h" in w for w in g["warn"]))
        seed()
        g = C.guide(D, {"seed_domain": D, "skip_codes": ["PAY_MAP", "ACT_TICKET"]})
        self.assertNotIn("PAY_MAP", self.todo(g))
        self.assertNotIn("ACT_TICKET", self.todo(g))

    def test_not_analysed(self):
        g = C.guide("new.com", {"seed_domain": "new.com"})
        self.assertEqual((g["now"], g["todo"]), (0, []))
        self.assertTrue(g["warn"][0].startswith("Not analysed"))


if __name__ == "__main__":
    unittest.main()
