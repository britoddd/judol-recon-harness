"""Follow-the-gambling-links: crawler, payment-name extractor, footer/boilerplate placement, hreflang, cluster from
the vault, and the deterministic category floor. No network: a fake Net serves canned pages."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import claims as C
from harness import parsers as p
from harness import vault
from harness.net import Resp
from harness.stages import Ctx, cluster, content, payment

HOME = """<html><head><link rel="alternate" hreflang="de" href="https://www.gamereactor.de/">
<link rel="alternate" hreflang="es" href="https://www.gamereactor.es/"></head><body>
<nav><a href="/news/">News</a><a href="/gambling/">Gambling</a></nav><main><h1>Game news</h1><p>Review terbaru.</p></main>
<footer><a href="https://t.me/x">Telegram</a></footer></body></html>"""
HUB = """<main><h1>Panduan kasino</h1><a href="/situs-slot/">Situs slot</a><a href="/visit/149348">Main</a>
<a href="/login">Masuk</a></main>"""
GUIDE = """<main><h1>Situs slot</h1><p>Situs slot dan casino. Bonus deposit 120%. Deposit min Rp 50.000. Withdraw cepat.</p>
<h2 id="metode-pembayaran">Metode Pembayaran: Bank, QRIS, E-Wallet dan Kripto</h2>
<p>Bank BCA, BRI, Mandiri; OVO, DANA, GoPay; QRIS. Kami mungkin menerima komisi dari mitra.</p>
<h2>FAQ</h2><p>transfer dana ke usaha mandiri</p><a href="/visit/149349">Klaim</a></main>"""
PAGES = {"https://seed.asia/gambling/": HUB, "https://seed.asia/situs-slot/": GUIDE}


class FakeNet:
    def __init__(self):
        self.calls = []

    def get(self, url, **kw):
        self.calls.append(url)
        body = PAGES.get(url)
        return Resp(200 if body else 404, url, {}, (body or "nf").encode())


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(vault, "OUT", Path(self.tmp.name))
        self.p.start()
        vault.save_raw("seed.asia", "home.html", HOME.encode())
        vault.save("seed.asia", "liveness", {"get": {"status": 200}})
        self.net = FakeNet()
        self.ctx = Ctx("seed.asia", {}, self.net)

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_crawl_follows_two_levels_and_never_affiliate_or_login(self):
        c = content.run(self.ctx)
        self.assertEqual(self.net.calls, ["https://seed.asia/gambling/", "https://seed.asia/situs-slot/"])
        self.assertEqual(c["judol_pages"], ["https://seed.asia/situs-slot/"])
        self.assertEqual(c["rule_category"], "judol")
        g = c["crawl"][1]
        self.assertEqual(g["payment_section"], "Metode Pembayaran: Bank, QRIS, E-Wallet dan Kripto")
        self.assertEqual(sorted(g["mentions"]), ["bca", "bri", "dana", "gopay", "mandiri", "ovo", "qris"])
        self.assertEqual(g["extras"]["min_deposit"], "Deposit min Rp 50.000")
        vault.save("seed.asia", "content", c)
        pay = payment.run(self.ctx)  # /deposit 404s, the guide page still yields the methods
        self.assertEqual(pay["status"], 404)
        self.assertEqual(pay["guide_pages"], ["https://seed.asia/situs-slot/"])
        self.assertIn("gopay", pay["methods_named"])
        self.assertFalse(pay["found"])  # names only: no account numbers, so no PAY_* claim
        self.assertEqual(pay["extras"]["min_deposit"], "Deposit min Rp 50.000")

    def test_boilerplate_footer_judol_stays_cautious(self):
        html = """<main><h1>Berita kota</h1><p>Banjir di pusat kota.</p></main>
        <div class="footer-partner"><a href="https://x.com/">slot gacor maxwin</a> deposit pulsa togel</div>"""
        pl = p.placement(html)
        self.assertEqual(pl["placement"], "boilerplate")
        home = p.content_signals(p.visible_text(html))
        self.assertTrue(home["judol_like"])  # the old home-only rule would have said judol
        self.assertIsNone(content.rule_category(home, pl, []))
        A = {"content": {"judol_like": True, "rule_category": None}, "classify": {"category": "tidak_yakin"}}
        self.assertEqual(C.auto_category(A), "tidak_yakin")

    def test_category_floor_beats_model_doubt(self):
        A = {"content": {"rule_category": "judol"}, "classify": {"category": "tidak_yakin"}}
        self.assertEqual(C.auto_category(A), "judol")
        A["classify"]["category"] = "penipuan"  # the model names another category: stay cautious
        self.assertEqual(C.auto_category(A), "tidak_yakin")
        self.assertEqual(C.auto_category({"content": {"judol_like": True}, "classify": {}}), "judol")  # old artifact

    def test_payment_mentions_ignore_plain_words(self):
        self.assertEqual(p.payment_mentions("Ada dana bantuan, usaha mandiri, cincin permata."), {})
        m = p.payment_mentions("Bank Mandiri, Permata Bank, ShopeePay dan DANA, Link Aja, virtual account")
        self.assertEqual(sorted(m), ["dana", "linkaja", "mandiri", "permata", "shopeepay", "virtual account"])

    def test_affiliate_and_disclosure(self):
        a = p.ad_audit(GUIDE)
        self.assertEqual(a["affiliate_paths"], ["/visit/149349"])
        self.assertTrue(any("komisi" in d for d in a["disclosure"]))

    def test_hreflang_feeds_cluster_candidates(self):
        self.assertEqual(p.hreflang_domains(HOME, "https://seed.asia/", "seed.asia"), ["gamereactor.de", "gamereactor.es"])
        vault.save("seed.asia", "altlinks", {"hreflang": ["gamereactor.de"]})
        self.assertEqual(cluster.candidates(self.ctx)["gamereactor.de"], ["hreflang"])

    def test_cluster_matches_tracker_reused_by_another_seed(self):
        vault.save("seed.asia", "trackers", {"ids": {"gtm": ["GTM-5MHK295J"]}})
        vault.save("seed.asia", "favicon", {"mmh3": 123})
        vault.save("other.xyz", "trackers", {"ids": {"gtm": ["GTM-5MHK295J"], "ga4": ["G-AAAAAAAA"]}})
        vault.save("other.xyz", "favicon", {"mmh3": 123})
        vault.save("unrelated.com", "trackers", {"ids": {"gtm": ["GTM-OTHER1"]}})
        self.assertEqual(cluster.candidates(self.ctx), {"other.xyz": ["vault:GTM-5MHK295J", "vault:favicon"]})

    def test_rtp_and_jam_gacor_pages_are_followed(self):
        home = '<nav><a href="/rtp-live/">RTP Live</a><a href="/jam-gacor/">Jam Gacor</a><a href="/about/">About</a></nav>'
        self.assertEqual([x["url"] for x in p.gambling_links(home, "https://seed.asia/", "seed.asia")],
                         ["https://seed.asia/rtp-live/", "https://seed.asia/jam-gacor/"])
        table = "RTP Live hari ini: Gates of Olympus 96.5% | Mahjong Ways 97.1% | Starlight 95.8% | deposit"
        self.assertTrue(p.content_signals(table)["has_rtp_table"])

    def test_deposit_from_payment_names_and_provider_judol(self):
        s = p.content_signals("Slot gacor hari ini dari PG Soft dan Pragmatic, jackpot maxwin. Bayar via GoPay, OVO, QRIS.")
        self.assertTrue(s["has_deposit"])
        self.assertTrue(s["judol_like"])
        s = p.content_signals("Main slot dari PG Soft dan Pragmatic, jackpot besar.")  # no deposit word: provider + game
        self.assertFalse(s["has_deposit"])
        self.assertTrue(s["judol_like"])
        self.assertFalse(p.content_signals("Ada dana bantuan untuk usaha mandiri warga.")["has_deposit"])

    def test_min_deposit_word_orders(self):
        self.assertEqual(p.pay_extras("Minimum deposit: Rp 25.000")["min_deposit"], "Minimum deposit: Rp 25.000")
        self.assertEqual(p.pay_extras("minimal depo 10rb")["min_deposit"], "minimal depo 10rb")


if __name__ == "__main__":
    unittest.main()
