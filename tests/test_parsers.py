import base64
import datetime as dt
import unittest

import mmh3
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from harness import parsers as p
from harness.net import Net


class T(unittest.TestCase):
    def test_normalize_domain(self):
        self.assertEqual(p.normalize_domain("HTTPS://www.Slot-Gacor.XYZ:443/deposit?x=1"), "slot-gacor.xyz")
        with self.assertRaises(ValueError):
            p.normalize_domain("not a domain")

    def test_etld1(self):
        self.assertEqual(p.etld1("a.b.slot123.co.id"), "slot123.co.id")
        self.assertEqual(p.etld1("*.slot123.xyz"), "slot123.xyz")

    def test_favicon_uses_shodan_encoding(self):
        b = bytes(range(256)) * 2  # >57 bytes so encodebytes inserts newlines
        self.assertEqual(p.favicon_hash(b), mmh3.hash(base64.encodebytes(b)))
        self.assertNotEqual(p.favicon_hash(b), mmh3.hash(base64.b64encode(b)))

    def test_cert_san(self):
        k = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "slot123.xyz")])
        now = dt.datetime.now(dt.timezone.utc)
        c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
             .serial_number(0xABC).not_valid_before(now).not_valid_after(now + dt.timedelta(days=90))
             .add_extension(x509.SubjectAlternativeName([x509.DNSName("slot123.xyz"), x509.DNSName("hoki123-slot.com")]), False)
             .sign(k, hashes.SHA256()))
        info = p.cert_info(c.public_bytes(serialization.Encoding.DER))
        self.assertEqual(info["san"], ["hoki123-slot.com", "slot123.xyz"])
        self.assertEqual(info["serial"], "abc")

    def test_trackers(self):
        html = """gtag('config','G-7XK9QW2LMP'); GTM-5TQ8ZRD data-ad-client="ca-pub-4192837561029384"
                  fbq('init', '112233445566778'); UA-12345-1"""
        t = p.trackers(html)
        self.assertEqual(t["ga4"], ["G-7XK9QW2LMP"])
        self.assertEqual(t["gtm"], ["GTM-5TQ8ZRD"])
        self.assertEqual(t["adsense"], ["ca-pub-4192837561029384"])
        self.assertEqual(t["meta_pixel"], ["112233445566778"])
        self.assertEqual(t["ua"], ["UA-12345-1"])

    def test_payment(self):
        txt = ("Bank BCA 7390118842 a/n PT Sinar Kemenangan Digital | BRI: 0021-01-004455-30-1 atas nama SLOT123 | "
               "DANA 0812-8899-1122 a/n SLOT123 | QRIS NMID: ID2024339812001 | Virtual Account 3901 0812 8899 1122")
        r = p.payment(txt)
        bca = next(b for b in r["bank"] if b["provider"] == "BCA")
        self.assertEqual(bca["number"], "7390118842")
        self.assertEqual(bca["owner"], "PT Sinar Kemenangan Digital")
        self.assertIn("002101004455301", [b["number"] for b in r["bank"]])
        self.assertEqual(r["ewallet"][0]["number"], "081288991122")
        self.assertEqual(r["qris_nmid"], ["ID2024339812001"])
        self.assertEqual(r["va"][0]["prefix"], "3901")
        self.assertTrue(p.number_in("0021 01 004455 30 1", "<td>0021-01-004455-30-1</td>"))
        self.assertFalse(p.number_in("9999999999", txt))

    def test_mirror_domains_filter(self):
        html = ('<h1>Link Alternatif</h1><a href="https://slot-a.com">1</a><a href="https://www.slot-b.net/x">2</a>'
                '<a href="https://facebook.com/p">fb</a><a href="https://www.alibaba.com">ali</a>'
                '<a href="https://www.miit.gov.cn">icp</a><a href="https://komdigi.go.id">gov</a>'
                '<a href="https://play.google.com/store">play</a><a href="/home">self</a>')
        keep, drop = p.mirror_domains(html, "https://seed.com/link-alternatif", "seed.com")
        self.assertEqual(keep, ["slot-a.com", "slot-b.net"])
        self.assertEqual(set(drop), {"facebook.com", "alibaba.com", "miit.gov.cn", "komdigi.go.id", "google.com"})

    def test_is_alt_page(self):
        from harness.stages.altlinks import is_alt_page
        self.assertTrue(is_alt_page("https://seed.com/link-alternatif", "<h1>Link Alternatif Resmi</h1>"))
        self.assertFalse(is_alt_page("https://seed.com/", "<h1>Link Alternatif</h1>"))  # redirected to home
        self.assertFalse(is_alt_page("https://seed.com/link-alternatif", "<h1>Consumer Electronics</h1>"))

    def test_payment_labeled_cards(self):
        txt = ("Bank: BCA\nNo. Rek: 7390 1188 42\nA/N: Sinar Jaya\n"
               "Bank : Mandiri\nNomor Rekening : 123-00-4455667-8\nAtas Nama : Budi Santoso\n"
               "E-Wallet: OVO\nNo Rek: 0812-8899-1122\nA/N: SLOT123\n")
        r = p.payment(txt)
        got = {(x["provider"], x["number"], x["owner"]) for x in r["bank"] + r["ewallet"]}
        self.assertIn(("BCA", "7390118842", "Sinar Jaya"), got)
        self.assertIn(("MANDIRI", "1230044556678", "Budi Santoso"), got)
        self.assertEqual(r["ewallet"][0]["provider"], "OVO")
        self.assertEqual(r["ewallet"][0]["owner"], "SLOT123")
        self.assertTrue(all(x["via"] == "label" for x in r["bank"]))

    def test_payment_labeled_needs_provider(self):
        r = p.payment("Silakan transfer dana ke rekening 1234567890 a/n Admin")
        self.assertEqual(r["bank"] + r["ewallet"], [])  # lowercase 'dana' is a word, not the e-wallet

    def test_payment_new_banks_and_no_dup(self):
        r = p.payment("BANK MEGA 4455667788 a/n PT Maju | Rekening BJB: 0099887766 a/n CV Untung")
        nums = [x["number"] for x in r["bank"]]
        self.assertEqual(sorted(nums), ["0099887766", "4455667788"])
        self.assertEqual(len(nums), len(set(nums)))

    def test_content_and_legal(self):
        s = p.content_signals("SLOT GACOR hari ini! Bonus New Member 100%. Deposit & WD cepat. Togel pasaran Hongkong, Sydney. "
                              "RTP 96.5% 97% 95,1%")
        self.assertTrue(s["judol_like"])
        self.assertTrue(s["has_rtp_table"])
        self.assertIn("hongkong", s["pasaran"])
        self.assertTrue(p.legal_claims("Berlisensi resmi PAGCOR"))

    def test_classify_path(self):
        home = "<!doctype html><html>home</html>"
        self.assertEqual(p.classify_path("/.env", "APP_ENV=prod\nDB_HOST=1.2.3.4\nDB_DATABASE=x\n", home), "env")
        self.assertIsNone(p.classify_path("/.env", home, home))  # soft-404 returns home page
        self.assertEqual(p.classify_path("/.git/HEAD", "ref: refs/heads/main\n", home), "git")
        self.assertEqual(p.classify_path("/.git/config", "[core]\n\trepositoryformatversion = 0", home), "git")
        self.assertEqual(p.classify_path("/storage/logs/laravel.log",
                                         "[2026-12-05 06:58:12] production.ERROR: boom", home), "log")
        self.assertEqual(p.classify_path("/.well-known/", "<html><title>Index of /.well-known</title>", home), "dirlist")

    def test_redact(self):
        r = p.redact("Bet placed user_id=88213 amount=20000 NIK 3201234567890123 phone=081234567890 password=hunter2")
        for leak in ("88213", "3201234567890123", "081234567890", "hunter2"):
            self.assertNotIn(leak, r)
        self.assertIn("amount=20000", r)
        self.assertIn("user_id=88*13", r)  # partial censor keeps the record visibly real
        self.assertIn("NIK 32************23", r)
        self.assertIn("password=[REDACTED]", r)

    def test_cluster_rule(self):
        self.assertTrue(p.cluster_valid({"favicon", "tracker"}))
        self.assertTrue(p.cluster_valid({"san", "ip"}))
        self.assertFalse(p.cluster_valid({"ip", "ns"}))  # weak signals never alone
        self.assertFalse(p.cluster_valid({"favicon"}))

    def test_ad_audit_and_pattern(self):
        a = p.ad_audit('<a rel="sponsored nofollow" href="https://x.com/?ref=abc">x</a>'
                       '<a href="https://play.google.com/store/apps/details?id=com.slot123.app">app</a><a href="/dl/slot.apk">apk</a>')
        self.assertEqual(a["affiliate_params"], ["ref"])
        self.assertEqual(a["sponsored_links"], 1)
        self.assertEqual(a["play_store"], ["com.slot123.app"])
        self.assertEqual(a["apk_links"], ["/dl/slot.apk"])
        self.assertEqual(p.name_pattern("slot123-login.com", "contoh-slot123.xyz"), ["slot123"])
        self.assertEqual(p.name_pattern("slot-gacor.com", "gacor-slot.net"), [])  # generic words only

    def test_pay_extras(self):
        e = p.pay_extras("Minimal deposit Rp10.000 | Min WD Rp 50.000 | Online 24 jam")
        self.assertIn("10.000", e["min_deposit"])
        self.assertIn("50.000", e["min_withdraw"])
        self.assertIn("24 jam", e["hours"])

    def test_estimate_rules(self):
        from harness.claims import estimate
        e = estimate([{"item_code": c} for c in ("EVID_BASIC", "PAY_BANK", "ACT_TICKET", "ACT_ADUAN")])
        self.assertEqual(e["raw"], 8)  # ACT_* counted once (highest)
        e = estimate([{"item_code": c} for c in ("PAY_BANK", "PAY_QRIS", "PAY_VA", "PAY_EWALLET", "PAY_MAP", "DEEP_ENV")])
        self.assertEqual(e["capped"], 20)
        self.assertEqual(estimate([{"item_code": "PAY_DOSSIER"}])["raw"], 0)  # JURI without AUTO

    def test_auto_fill(self):
        from harness.claims import auto_category, resolve
        A = lambda rule, ai: {"content": {"judol_like": rule}, "classify": {"category": ai},
                              "liveness": {"first_seen": "2026-12-05T07:00:00+00:00"}}
        self.assertEqual(auto_category(A(True, "judol")), "judol")
        self.assertEqual(auto_category(A(True, None)), "judol")  # no model key: rules alone
        self.assertEqual(auto_category(A(False, "judol")), "tidak_yakin")  # model alone is not evidence
        self.assertEqual(auto_category(A(True, "penipuan")), "tidak_yakin")
        r = resolve({"seed_domain": "x.com"}, A(True, "judol"))
        self.assertEqual(r["found_at"], "2026-12-05T14:00:00+07:00")
        self.assertEqual(r["auto"], ["found_at", "category_claim"])
        self.assertEqual(resolve({"found_at": "2026-12-05T10:00:00+07:00", "category_claim": "penipuan"}, A(True, "judol"))["auto"], [])

    def test_net_blocks_write_methods(self):
        n = Net(log_path=__import__("pathlib").Path("NUL" if __import__("os").name == "nt" else "/dev/null"))
        for m in ("POST", "PUT", "PATCH", "DELETE"):
            with self.assertRaises(RuntimeError):
                n.request(m, "https://example.invalid/")


if __name__ == "__main__":
    unittest.main()
