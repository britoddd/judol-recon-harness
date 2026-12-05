import json
import unittest

from harness import dossier, turns


class Dossier(unittest.TestCase):
    def test_claims_block_is_the_exact_file(self):  # the dossier says it is copied "persis": it must parse back equal
        cj = {"submission_id": "SUB-1", "team": "t", "seed_domain": "a.com", "category_claim": "judol",
              "found_at": "2026-12-05T14:20:00+07:00",
              "claims": [{"item_code": "EVID_BASIC", "evidence_page": 3},
                         {"item_code": "ACT_TICKET", "evidence_page": 9, "ref_id": "HS-2291-XYZ"}],
              "cluster_claim": [f"mirror-{i}-slot.com" for i in range(12)],
              "tools_used": ["httpx", "dnspython", "python-whois", "cryptography", "mmh3", "crt.sh", "urlscan.io"],
              "ai_used": ["deepseek/deepseek-v4.1-flash:uncensored via Netra (api.netraruntime.com)"], "contact": None}
        text = dossier.claims_block(cj)
        self.assertEqual(json.loads(text), cj)
        self.assertTrue(all(len(line) <= 100 for line in text.splitlines()))

    def test_ai_used_format(self):  # committee example: "<model> via Netra (<host>)"
        from harness import model
        self.assertRegex(model.AI_USED, r"^deepseek/\S+ via Netra \([a-z0-9.-]+\)$")

    def test_tgl_wib(self):
        self.assertEqual(dossier.tgl("2026-12-05T07:20:00+00:00"), "5 Desember 2026, 14:20 WIB")
        self.assertEqual(dossier.tgl("2026-12-05T14:20:00+07:00", short=True), "5 Des 2026 14:20 WIB")
        self.assertEqual(dossier.tgl("not a date"), "not a date")

    def test_readable_drops_mojibake_lines_only(self):
        text, dropped = dossier.readable("Slot Gacor\nÃƒÆ'Ã¢â‚¬Å¡Ã‚Â©\nDeposit")
        self.assertEqual((text, dropped), ("Slot Gacor\nDeposit", 1))


class TwoActions(unittest.TestCase):
    def test_auto_runs_up_to_two_and_one_browser_step(self):
        st = {"action": "stage", "stage": "payment"}
        cap = {"action": "capture", "path": "/promo"}
        b1, b2 = {"action": "browse", "op": "open", "arg": "/"}, {"action": "browse", "op": "click", "arg": 3}
        self.assertEqual(turns.runnable([st, cap, st], True), [(0, st), (1, cap)])
        self.assertEqual(turns.runnable([b1, b2, cap], True), [(0, b1), (2, cap)])
        self.assertEqual(turns.runnable([None, st], True), [(1, st)])

    def test_without_auto_only_local_reads_run(self):
        rd = {"action": "read", "path": "raw/home.html"}
        self.assertEqual(turns.runnable([{"action": "stage", "stage": "dns"}, rd], False), [(1, rd)])


class RepeatFailure(unittest.TestCase):
    def test_fail_key_ignores_the_reason(self):
        a = {"action": "sheet", "fields": {"Status": "Confirmed judol"}, "why": "first"}
        b = {"why": "second try", "fields": {"Status": "Confirmed judol"}, "action": "sheet"}
        self.assertEqual(turns.fail_key(a), turns.fail_key(b))
        self.assertNotEqual(turns.fail_key(a), turns.fail_key({**a, "fields": {"Status": "Reported"}}))


if __name__ == "__main__":
    unittest.main()
