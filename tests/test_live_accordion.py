"""Live browser: accordions / FAQ / tabs get ids, lower-page elements get ids after a scroll, and 'expand' opens
collapsed sections without following links or opening menus. Uses headless Chromium; skipped if it is missing."""
import unittest

from harness.live import ELEMENTS_JS, EXPAND_JS, VIEW_TEXT_JS

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

NAV = "".join(f'<a href="/p{i}">Link {i}</a> ' for i in range(120))  # more than MAX_EL above the accordion
PAGE = f"""<html><body><nav><button aria-expanded="false" class="menu-toggle" onclick="window.menu=1">Menu</button>
{NAV}</nav><div style="height:2500px"></div>
<div class="faq-item"><div class="faq-question" style="cursor:pointer" onclick="this.nextElementSibling.hidden=false">
Metode Pembayaran</div><div class="faq-answer" hidden>BCA, OVO, DANA, QRIS</div></div>
<button aria-expanded="false" aria-controls="c2" onclick="document.getElementById('c2').hidden=false;
this.setAttribute('aria-expanded','true')">Syarat Bonus</button><div id="c2" hidden>Minimal deposit Rp 50.000</div>
<details><summary>Cara Withdraw</summary>Withdraw min Rp 100.000</details>
<a href="https://elsewhere.example/" aria-expanded="false">External</a>
<div class="accordion" style="cursor:pointer">{'long panel text ' * 20}</div></body></html>"""


@unittest.skipIf(sync_playwright is None, "playwright not installed")
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.pw = sync_playwright().start()
            cls.b = cls.pw.chromium.launch()
        except Exception as e:  # browser binary missing outside the container
            raise unittest.SkipTest(f"chromium unavailable: {e}")

    @classmethod
    def tearDownClass(cls):
        cls.b.close()
        cls.pw.stop()

    def setUp(self):
        self.pg = self.b.new_page(viewport={"width": 1280, "height": 800})
        self.pg.set_content(PAGE)

    def tearDown(self):
        self.pg.close()

    def els(self):
        return self.pg.evaluate(ELEMENTS_JS, 80)

    def test_scroll_brings_lower_toggles_into_the_list(self):
        top = [e["text"] for e in self.els()]
        self.assertNotIn("Metode Pembayaran", top)  # the 80 slots go to what is near the view
        self.pg.evaluate("scrollTo(0, 2600)")
        self.pg.wait_for_timeout(200)
        els = {e["text"]: e for e in self.els()}
        self.assertEqual(els["Metode Pembayaran"]["toggle"], "toggle")  # JS div header, no aria
        self.assertEqual(els["Syarat Bonus"]["toggle"], "closed")
        self.assertEqual(els["Cara Withdraw"]["toggle"], "closed")
        self.assertFalse(any(t.startswith("long panel") for t in els))  # a whole panel is not a header

    def test_click_by_id_opens_a_div_accordion(self):
        self.pg.evaluate("scrollTo(0, 2600)")
        e = next(x for x in self.els() if x["text"] == "Metode Pembayaran")
        self.pg.click(f'[data-jr="{e["id"]}"]')
        self.assertIn("BCA, OVO, DANA, QRIS", self.pg.evaluate(VIEW_TEXT_JS, 3000))

    def test_expand_opens_sections_but_not_menus_or_links(self):
        n = self.pg.evaluate(EXPAND_JS, 30)
        self.assertEqual(n, 2)  # <details> + the aria-expanded section
        self.assertEqual(self.pg.url, "about:blank")  # the external aria link was not followed
        self.assertIsNone(self.pg.evaluate("window.menu"))  # the nav menu toggle was not clicked
        self.pg.evaluate("scrollTo(0, 2600)")
        text = self.pg.evaluate(VIEW_TEXT_JS, 3000)
        self.assertIn("Minimal deposit Rp 50.000", text)
        self.assertIn("Withdraw min Rp 100.000", text)


if __name__ == "__main__":
    unittest.main()
