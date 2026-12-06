"""Pure parsers. No network. Each one has a test in tests/test_parsers.py."""
import base64
import html as htmllib
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import mmh3
import tldextract
from cryptography import x509

_tld = tldextract.TLDExtract(suffix_list_urls=())  # bundled PSL snapshot, no network


# ---------- domains ----------
def normalize_domain(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"^[a-z]+://", "", s).split("/")[0].split("?")[0].split("#")[0]
    s = s.split("@")[-1].split(":")[0].rstrip(".")
    if s.startswith("www."):
        s = s[4:]
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z0-9-]{2,}", s.encode("idna").decode()):
        raise ValueError(f"not a domain: {s!r}")
    return s


def etld1(host: str) -> str:
    r = _tld(host.lower().lstrip("*."))
    return getattr(r, "top_domain_under_public_suffix", None) or r.registered_domain


# ---------- favicon (Shodan method) ----------
def favicon_hash(content: bytes) -> int:
    # Shodan uses base64 *with* newlines every 76 chars (encodebytes), then signed mmh3 32-bit.
    return mmh3.hash(base64.encodebytes(content))


# ---------- TLS certificate ----------
def cert_info(der: bytes) -> dict:
    c = x509.load_der_x509_certificate(der)
    try:
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        san = []
    return {
        "subject": c.subject.rfc4514_string(),
        "issuer": c.issuer.rfc4514_string(),
        "serial": format(c.serial_number, "x"),
        "not_before": c.not_valid_before_utc.isoformat(),
        "not_after": c.not_valid_after_utc.isoformat(),
        "san": sorted(set(san)),
    }


# ---------- HTML helpers ----------
def visible_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)<(br|/p|/div|/li|/tr|/h\d|/td|/th|/section|/article)\b[^>]*>", "\n", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"[ \t\r\f\v]+", " ", htmllib.unescape(html))  # keep line breaks: they bound a payment row
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def links(html: str, base: str) -> list[tuple[str, str]]:
    """[(absolute_href, anchor_text)]"""
    out = []
    for m in re.finditer(r'(?is)<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>', html):
        href = m.group(1).strip()
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        out.append((urljoin(base, href), visible_text(m.group(2))[:120]))
    return out


def external_domains(html: str, base: str, seed: str) -> list[str]:
    seen = []
    for href, _ in links(html, base):
        host = urlparse(href).hostname or ""
        d = etld1(host) if host else ""
        if d and d != etld1(seed) and d not in seen:
            seen.append(d)
    return seen


# Well-known platforms a page links to from its header / footer: never a judol mirror. Fixed, auditable list.
PLATFORMS = {
    "facebook.com", "fb.com", "fb.me", "instagram.com", "twitter.com", "x.com", "youtube.com", "youtu.be", "tiktok.com",
    "linkedin.com", "pinterest.com", "reddit.com", "threads.net", "whatsapp.com", "wa.me", "t.me", "telegram.org",
    "telegram.me", "line.me", "discord.com", "discord.gg", "google.com", "google.co.id", "goo.gl", "gstatic.com",
    "googleapis.com", "googletagmanager.com", "google-analytics.com", "doubleclick.net", "apple.com", "microsoft.com",
    "amazon.com", "cloudflare.com", "jsdelivr.net", "bootstrapcdn.com", "wordpress.org", "wordpress.com", "github.com",
    "wikipedia.org", "play.google.com", "apps.apple.com", "alibaba.com", "alibabagroup.com", "aliexpress.com",
    "alicdn.com", "alipay.com", "1688.com", "taobao.com", "tmall.com", "lazada.com", "lazada.co.id", "tokopedia.com",
    "shopee.co.id", "bukalapak.com", "blibli.com", "trendyol.com", "ebay.com", "accio.com", "livechatinc.com",
    "tawk.to", "zendesk.com", "jivosite.com", "trustpilot.com",
}
_PUBLIC_SFX = re.compile(r"(?i)(?:^|\.)(?:gov|go\.id|mil|edu|ac\.id|sch\.id|gov\.[a-z]{2}|edu\.[a-z]{2}|ac\.[a-z]{2})$")


def mirror_domains(html: str, base: str, seed: str) -> tuple[list[str], list[str]]:
    """(mirrors, dropped): external domains on a 'link alternatif' page, minus well-known platforms and
    government / education domains. Dropped ones are kept for the record, never claimed."""
    keep, drop = [], []
    for d in external_domains(html, base, seed):
        (drop if d in PLATFORMS or _PUBLIC_SFX.search(d) else keep).append(d)
    return keep, drop


# ---------- trackers ----------
TRACKER_RE = {
    "ga4": r"\bG-[A-Z0-9]{8,12}\b",
    "ua": r"\bUA-\d{4,10}-\d{1,4}\b",
    "gtm": r"\bGTM-[A-Z0-9]{4,8}\b",
    "adsense": r"\bca-pub-\d{16}\b",
    "meta_pixel": r"""fbq\(\s*['"]init['"]\s*,\s*['"](\d{10,20})['"]""",
}


def trackers(html: str) -> dict:
    return {k: sorted(set(re.findall(rx, html))) for k, rx in TRACKER_RE.items()}


def ad_audit(html: str) -> dict:
    """ADS_AUDIT / ADS_STORE extras: affiliate params, sponsored links, APK / Play Store links (not downloaded)."""
    hrefs = re.findall(r'(?i)href\s*=\s*["\']([^"\']+)', html)
    return {
        "affiliate_params": sorted({m.lower() for h in hrefs for m in re.findall(r"[?&](ref|aff|affiliate|clickid|referral|reff|utm_source)=", h, re.I)}),
        "sponsored_links": len(re.findall(r'(?i)rel\s*=\s*["\'][^"\']*sponsored', html)),
        "play_store": sorted(set(re.findall(r"play\.google\.com/store/apps/details\?id=([\w.]+)", html))),
        "apk_links": sorted({h for h in hrefs if re.search(r"(?i)\.apk(\?|$)", h)})[:10],
        "affiliate_paths": sorted({urlparse(h).path for h in hrefs if AFF_PATH_RX.search(urlparse(h).path)})[:20],
        "disclosure": disclosures(visible_text(html)),
    }


GENERIC_TOKENS = {"slot", "gacor", "login", "link", "alt", "alternatif", "daftar", "togel", "rtp", "apk", "resmi",
                  "online", "situs", "maxwin", "bet", "win", "www", "app", "official", "game", "games", "vip", "contoh"}


def name_pattern(a: str, b: str) -> list[str]:
    """'pola seri': shared distinctive tokens in two registered domains (e.g. slot123-login.com ~ slot123-rtp.net)."""
    tok = lambda d: {t for t in re.split(r"[^a-z0-9]+", d.lower().split(".")[0]) if len(t) >= 4 and t not in GENERIC_TOKENS}
    return sorted(tok(a) & tok(b))


_MIN = r"min(?:imal|imum|\.)?"
_AMT = r"(?:rp\.?\s?)?\d(?:[\d.,]*\d)?\s*(?:rb|ribu|k|jt|juta)?"


def pay_extras(text: str) -> dict:
    """PAY_MAP extras: minimum deposit / withdraw and operating hours, quoted from the page.
    Both word orders: 'minimal deposit Rp 10.000' and 'deposit min Rp 50.000'."""
    q = lambda rx: (m.group(0).strip() if (m := re.search(rx, text, re.I)) else None)
    return {
        "min_deposit": q(rf"{_MIN}\s*(?:deposit|depo)\W{{0,15}}{_AMT}|(?:deposit|depo)\s*{_MIN}\W{{0,15}}{_AMT}"),
        "min_withdraw": q(rf"{_MIN}\s*(?:withdraw|wd|penarikan)\W{{0,15}}{_AMT}|(?:withdraw|wd|penarikan)\s*{_MIN}\W{{0,15}}{_AMT}"),
        "hours": q(r"(?:online|layanan|buka|jam operasional|live chat)\W{0,20}24\s*jam|24\s*jam\s*(?:nonstop|online)?"),
    }


# ---------- judol content signals ----------
KEYWORDS = [
    "slot gacor", "gacor", "maxwin", "rtp", "togel", "toto", "judi", "kasino", "casino", "sportsbook",
    "sabung ayam", "scatter", "bonus new member", "deposit", "withdraw", "wd", "depo", "pragmatic",
    "pg soft", "pgsoft", "habanero", "live casino", "tembak ikan", "bandar", "agen slot", "situs slot",
    "jackpot", "rtp live", "jam gacor", "spadegaming", "microgaming", "joker123", "nolimit city",
]
PROVIDERS = {"pragmatic", "pg soft", "pgsoft", "habanero", "spadegaming", "microgaming", "joker123", "nolimit city"}
GAME_RX = r"(?<![a-z])(?:slot|casino|kasino|jackpot|rtp|gacor|maxwin|scatter)(?![a-z])"
PAY_RX = r"(?<![a-z])(?:transfer\s+bank|e-?wallet|virtual\s+account)(?![a-z])"
PASARAN = ["singapore", "sgp", "hongkong", "hk", "sydney", "sdy", "macau", "cambodia", "taiwan", "china", "japan"]


def content_signals(text: str) -> dict:
    t = text.lower()
    kw = [k for k in KEYWORDS if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", t)]
    pas = [p for p in PASARAN if re.search(rf"(?<![a-z]){p}(?![a-z])", t)] if "togel" in t or "pasaran" in t else []
    rtp_pct = re.findall(r"\b\d{2}(?:[.,]\d{1,2})?\s?%", text)
    # deposit rail: the word itself, or a payment name from the fixed list (GoPay, OVO, QRIS, DANA in a list, VA...)
    dep = "deposit" in kw or "depo" in kw or bool(re.search(PAY_RX, t)) or bool(payment_mentions(text))
    provider_game = bool(PROVIDERS & set(kw)) and bool(re.search(GAME_RX, t))  # e.g. "PG Soft" + "slot gacor"
    return {
        "keywords": kw,
        "has_rtp_table": ("rtp" in kw or "rtp live" in kw) and len(rtp_pct) >= 3,
        "has_deposit": dep,
        "has_withdraw": "withdraw" in kw or "wd" in kw,
        "pasaran": pas,
        "judol_like": len(kw) >= 3 and (dep or provider_game or "slot gacor" in kw or "togel" in kw),
    }


LEGAL_RE = r"(?i)\b(pagcor|cura[cç]ao(?: egaming)?|malta gaming authority|\bMGA\b|isle of man|first cagayan|" \
           r"licen[sc]ed|berlisensi|lisensi resmi|certified rng|\bBMM\b|\bGLI\b|itech labs|18\+)"


def legal_claims(text: str) -> list[str]:
    out = []
    for m in re.finditer(LEGAL_RE, text):
        s = text[max(0, m.start() - 60): m.end() + 60].strip()
        if s not in out:
            out.append(s)
    return out[:10]


# ---------- payment ----------
BANKS = ["BCA", "BRI", "BNI", "MANDIRI", "CIMB", "DANAMON", "PERMATA", "BSI", "BTN", "JAGO", "SEABANK", "MAYBANK", "PANIN", "OCBC",
         "MEGA", "SINARMAS", "MUAMALAT", "BJB", "BTPN", "JENIUS", "NOBU", "ALLO", "BLU", "NEO", "JATIM", "JATENG", "DKI",
         "SUMUT", "BPD"]
EWALLETS = ["DANA", "OVO", "GOPAY", "LINKAJA", "SHOPEEPAY", "SAKUKU", "ISAKU", "DOKU", "ASTRAPAY"]
_NUM = r"(\d[\d .-]{6,24}\d)"
_OWNER = r"(?:a/n|a\.n\.?|atas nama|nama rekening|account name)[ \t]*[:\-]?[ \t]*([A-Za-z][\w .,'&-]{1,60}?)[ \t]*(?=\||\n|$)"
# 'No. Rek: 123..' with the bank named on another row (card / table layouts), not right before the number
_ACCT_LABEL = r"(?i)(?:no(?:mor)?\.?[ \t]*rek(?:ening)?\.?|norek|rekening|account[ \t]*(?:number|no\.?)|acc[ \t]*no\.?)"


def _provider_near(before: str, after: str) -> str | None:
    """Nearest bank / e-wallet name before the number (else after it on the same row). An all-lowercase hit is skipped,
    so 'transfer dana' or 'usaha mandiri' never becomes a provider."""
    rx = rf"(?i)(?<![A-Za-z])({'|'.join(BANKS + EWALLETS)})(?![A-Za-z])"
    hits = [m.group(1) for m in re.finditer(rx, before) if not m.group(1).islower()]
    if hits:
        return hits[-1].upper()
    m = next((m for m in re.finditer(rx, after.split("\n", 1)[0]) if not m.group(1).islower()), None)
    return m.group(1).upper() if m else None


def _labeled_accounts(text: str, out: dict) -> None:
    """Account numbers behind a 'No. Rek' style label; provider and owner may sit on nearby rows. Adds only numbers not
    already found, and only when a provider is named (a claim needs one)."""
    seen = {x["number"] for k in ("bank", "ewallet", "va") for x in out[k]}
    labels = list(re.finditer(rf"{_ACCT_LABEL}\W{{0,10}}?{_NUM}", text))
    for i, m in enumerate(labels):
        num = _digits(m.group(1))
        if not 8 <= len(num) <= 20 or num in seen:
            continue
        prev_end = labels[i - 1].end() if i else 0  # never borrow the bank / owner of the previous account
        nxt = labels[i + 1].start() if i + 1 < len(labels) else len(text)
        prov = _provider_near(text[max(prev_end, m.start() - 120): m.start()], text[m.end(): nxt])
        if not prov:
            continue
        own = (re.search(_OWNER, text[m.end(): min(nxt, m.end() + 160)], re.I | re.M)  # owner row after the number
               or re.search(_OWNER, text[max(prev_end, m.start() - 120): m.start()], re.I | re.M))
        eol = text.find("\n", m.end())
        kind = "ewallet" if prov in EWALLETS else "bank"
        out[kind].append({"provider": prov, "number": num, "owner": own.group(1).strip() if own else None,
                          "quote": text[max(prev_end, m.start() - 60): eol if eol != -1 else len(text)][:200].strip(),
                          "via": "label"})
        seen.add(num)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def payment(text: str) -> dict:
    out = {"bank": [], "ewallet": [], "qris_nmid": [], "va": []}
    for kind, names in (("bank", BANKS), ("ewallet", EWALLETS)):
        for name in names:
            for m in re.finditer(rf"(?<![A-Za-z]){name}(?![A-Za-z])\W{{0,40}}?{_NUM}", text):
                num = _digits(m.group(1))
                if not 8 <= len(num) <= 20:
                    continue
                eol = text.find("\n", m.end())
                line = text[m.start(): eol if eol != -1 else len(text)]  # owner must sit on the same row
                own = re.search(_OWNER, line, re.I)
                item = {"provider": name, "number": num, "owner": own.group(1).strip() if own else None,
                        "quote": line[:160].strip()}
                if not any(i["number"] == num and i["provider"] == name for i in out[kind]):
                    out[kind].append(item)
    for m in re.finditer(r"(?i)NMID\W{0,10}(ID\d{10,16})", text):
        if m.group(1) not in out["qris_nmid"]:
            out["qris_nmid"].append(m.group(1).upper())
    for m in re.finditer(rf"(?i)(?:\bVA\b|virtual account)\W{{0,40}}?{_NUM}", text):
        num = _digits(m.group(1))
        if len(num) >= 10 and not any(v["number"] == num for v in out["va"]):
            out["va"].append({"number": num, "prefix": num[:4], "quote": text[m.start(): m.end() + 60].strip()})
    _labeled_accounts(text, out)
    return out


def number_in(num: str, raw: str) -> bool:
    """Verification against raw response: digits must appear contiguously in the digit stream or the text."""
    d = _digits(num)
    return bool(d) and (d in _digits(raw) or d in re.sub(r"[\s.-]", "", raw))


# ---------- payment methods named on a guide page (no account number needed) ----------
# Fixed, auditable list -> (kind, regex). Deterministic: no model involved.
PAY_NAMES = {
    "bca": ("bank", r"bca"), "bni": ("bank", r"bni"), "bri": ("bank", r"bri"), "mandiri": ("bank", r"mandiri"),
    "cimb": ("bank", r"cimb(?:\s*niaga)?"), "permata": ("bank", r"permata(?:\s*bank)?"), "danamon": ("bank", r"danamon"),
    "ovo": ("ewallet", r"ovo"), "dana": ("ewallet", r"dana"), "gopay": ("ewallet", r"go[\s-]?pay"),
    "shopeepay": ("ewallet", r"shopee[\s-]?pay"), "linkaja": ("ewallet", r"link[\s-]?aja"),
    "qris": ("qris", r"qris"), "virtual account": ("va", r"virtual\s+account"),
}
AMBIGUOUS = {"dana", "mandiri", "permata"}  # also plain Indonesian words ("transfer dana", "usaha mandiri")
_PROV = r"(?<![a-z])(?:bca|bni|bri|cimb|danamon|ovo|go[\s-]?pay|shopee[\s-]?pay|link[\s-]?aja|qris|e-?wallet)(?![a-z])"
_SEP = r"\s*(?:[,/&|;·]|\s(?:dan|atau|and|or)\s)\s*"  # list separator: 'OVO, DANA' / 'OVO dan DANA'


def _in_list(text: str, m) -> bool:
    return bool(re.search(rf"(?i){_PROV}{_SEP}$", text[max(0, m.start() - 30): m.start()])
                or re.match(rf"(?i){_SEP}{_PROV}", text[m.end(): m.end() + 30]))


def payment_mentions(text: str) -> dict:
    """{provider: {kind, count, quote}}. An ambiguous name counts only in caps, as 'Bank X', or next to another
    provider in a list (e.g. 'OVO, DANA, GoPay')."""
    out = {}
    for name, (kind, rx) in PAY_NAMES.items():
        for m in re.finditer(rf"(?i)(?<![a-z]){rx}(?![a-z])", text):
            if name in AMBIGUOUS and not (
                    m.group(0).isupper() or re.search(r"(?i)bank\s*$", text[max(0, m.start() - 8): m.start()])
                    or _in_list(text, m)):
                continue
            hit = out.setdefault(name, {"kind": kind, "count": 0,
                                        "quote": " ".join(text[max(0, m.start() - 60): m.end() + 60].split())})
            hit["count"] += 1
    return out


def payment_section(html: str) -> tuple[str, str] | None:
    """(heading, section text) of the first heading about payment methods; the section runs to the next heading of
    the same or a higher level. Guide pages put banks / e-wallets there, not on /deposit."""
    m = re.search(r"(?is)<h([1-6])\b[^>]*>((?:(?!</h\1>).)*?(?:pembayaran|payment|metode deposit|cara deposit|"
                  r"deposit (?:dan|&|&amp;) (?:penarikan|withdraw))(?:(?!</h\1>).)*?)</h\1>", html)
    if not m:
        return None
    end = re.compile(rf"(?i)<h[1-{m.group(1)}]\b").search(html, m.end())
    return visible_text(m.group(2)), visible_text(html[m.end(): end.start() if end else m.end() + 30000])


# ---------- follow the gambling links ----------
GAMBLING_RX = re.compile(r"(?i)slot|poker|togel|kasino|casino|betting|sportsbook|gambl|baccarat|roulette|sabung|"
                         r"(?<![a-z])rtp(?![a-z])|gacor|jackpot|maxwin|scatter|pasaran|bocoran|"
                         r"(?<![a-z])judi(?![a-z])|t[aà]i[\s-]?x[iỉ]u|n[oổ][\s-]?h[uũ]")
AFF_PATH_RX = re.compile(r"(?i)/(?:visit|go|goto|out|recommends|refer|aff)/[\w.-]+/?$")
NO_FOLLOW_RX = re.compile(r"(?i)login|logout|signin|sign-in|register|wp-admin|wp-login|/cart|checkout|"
                          r"\.(?:apk|zip|pdf|jpe?g|png|gif|webp|svg)$")
CHROME_RX = re.compile(r"(?i)footer|sidebar|widget|partner|sponsor|banner|advert|(?<![a-z])ads?(?![a-z])")
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Zones(HTMLParser):
    """Split a page into main text and 'chrome' (footer / aside / sidebar / widget / partner / sponsor blocks) and
    note the zone of each anchor. ponytail: class/id keyword heuristic; add rendered-layout boxes if it misfires."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.main, self.chrome, self.anchors = [], [], []  # anchors: (href, in_chrome, text)
        self.ch = None  # [tag, depth] of the chrome element we are inside
        self.a = None

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            return
        at = dict(attrs)
        if self.ch:
            self.ch[1] += tag == self.ch[0]
        elif tag in ("footer", "aside") or CHROME_RX.search(f"{at.get('class') or ''} {at.get('id') or ''}"):
            self.ch = [tag, 1]
        if tag == "a" and at.get("href"):
            self.a = [at["href"].strip(), bool(self.ch), ""]

    def handle_endtag(self, tag):
        if tag == "a" and self.a:
            self.anchors.append(tuple(self.a))
            self.a = None
        if self.ch and tag == self.ch[0]:
            self.ch[1] -= 1
            if not self.ch[1]:
                self.ch = None

    def handle_data(self, data):
        (self.chrome if self.ch else self.main).append(data)
        if self.a:
            self.a[2] += data


def zones(html: str) -> _Zones:
    z = _Zones()
    z.feed(re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html))
    z.close()
    return z


def gambling_links(html: str, base: str, seed: str) -> list[dict]:
    """Same-site anchors whose path or text names a gambling product: [{url, text, chrome}], main-content links first.
    Affiliate exits (/visit/<id>) and login / register pages are never followed."""
    out, seen = [], {base.split("#")[0].rstrip("/")}
    for href, chrome, text in zones(html).anchors:
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        url = urljoin(base, href).split("#")[0]
        u = urlparse(url)
        if u.scheme not in ("http", "https") or etld1(u.hostname or "") != etld1(seed) or url.rstrip("/") in seen:
            continue
        if AFF_PATH_RX.search(u.path) or NO_FOLLOW_RX.search(u.path) or not GAMBLING_RX.search(u.path + " " + text):
            continue
        seen.add(url.rstrip("/"))
        out.append({"url": url, "text": " ".join(text.split())[:120], "chrome": chrome})
    return sorted(out, key=lambda x: (x["chrome"], x["url"].count("/")))


def placement(html: str) -> dict:
    """Is the judol content the page's own ('main') or a block slipped into a footer / partner / widget ('boilerplate')?"""
    z = zones(html)
    main, chrome = " ".join(z.main), " ".join(z.chrome)
    km, kc = content_signals(main)["keywords"], content_signals(chrome)["keywords"]
    hits = [c for h, c, t in z.anchors if GAMBLING_RX.search(h + " " + t)]
    a_main, a_chrome = hits.count(False), hits.count(True)
    lines = [ln for ln in visible_text(html).split("\n") if ln.strip()]
    judol_lines = sum(1 for ln in lines if content_signals(ln)["keywords"])
    where = "none" if not (km or kc or hits) else "main" if (len(km) >= 2 or a_main) else "boilerplate"
    return {"placement": where, "keywords_main": km, "keywords_chrome": kc, "gambling_anchors_main": a_main,
            "gambling_anchors_chrome": a_chrome, "judol_line_share": round(judol_lines / len(lines), 3) if lines else 0.0,
            "main_text_share": round(len(main) / max(1, len(main) + len(chrome)), 3)}


DISCLOSURE_RX = r"(?i)[^.\n]{0,140}\b(?:komisi|afiliasi|affiliate|commission|disclosure|bersponsor|sponsored)\b[^.\n]{0,140}"


def disclosures(text: str) -> list[str]:
    """Affiliate / commission disclosure sentences, quoted."""
    return list(dict.fromkeys(" ".join(m.group(0).split()) for m in re.finditer(DISCLOSURE_RX, text)))[:3]


def hreflang_domains(html: str, base: str, seed: str) -> list[str]:
    """Other registered domains the page declares as its language versions (<link rel=alternate hreflang=..>)."""
    out = []
    for tag in re.findall(r"(?is)<link\b[^>]*>", html):
        m = re.search(r'(?i)\bhref\s*=\s*["\']([^"\']+)', tag)
        if m and re.search(r"(?i)\bhreflang\s*=", tag):
            d = etld1(urlparse(urljoin(base, m.group(1))).hostname or "")
            if d and d != etld1(seed) and d not in out:
                out.append(d)
    return out


# ---------- sensitive path classification ----------
def classify_path(path: str, body: str, home_body: str) -> str | None:
    """Return the exposure kind, or None. Content-based, so a soft-404 home page never matches."""
    b = body.lstrip()
    if not b or b == home_body.lstrip() or b.lower().startswith(("<!doctype", "<html")):
        return "dirlist" if "Index of /" in body[:3000] else None
    if path.endswith(".env") and len(re.findall(r"(?m)^[A-Z][A-Z0-9_]{2,}=", body)) >= 3:
        return "env"
    if path.endswith(".git/config") and "[core]" in body:
        return "git"
    if path.endswith(".git/HEAD") and b.startswith("ref: refs/"):
        return "git"
    if path.endswith(".log") and re.search(r"\[\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d[^\]]*\]\s+\w+\.(ERROR|INFO|DEBUG|WARNING|CRITICAL)", body):
        return "log"
    if path.endswith(".map") and '"mappings"' in body:
        return "sourcemap"
    return None


SECRET_KEY_RE = re.compile(r"(?i)(pass|secret|key|token|salt|private|credential|auth)")


def env_pairs(body: str) -> list[tuple[str, str]]:
    return re.findall(r"(?m)^([A-Z][A-Z0-9_]{2,})=(.*)$", body)


# ---------- redaction (player data never leaves the vault / never sent to the model) ----------
def mask(v: str) -> str:
    """Partial censor: keeps length and edges so the record is visibly real, hides the identity (88213 -> 88*13)."""
    if len(v) <= 4:
        return v[:1] + "*" * (len(v) - 1)
    return v[:2] + "*" * (len(v) - 4) + v[-2:]


_m = lambda m: m.group(1) + mask(m.group(2))
REDACT = [
    (r"(?i)(\bNIK\b\W{0,5})(\d{16})", _m),
    (r"(?i)(\b(?:user_?id|player_?id|member_?id|uid|username|user)\s*[=:]\s*[\"']?)([\w.-]+)", _m),
    (r"(?i)(\b(?:phone|hp|no_?hp|telp|msisdn|whatsapp|wa)\s*[=:]\s*)(\+?\d[\d-]{7,15})", _m),
    (r"(?i)(\bemail\s*[=:]\s*)(\S+)(?=@)", _m),
    (r"(?i)(\b(?:password|passwd|pwd|pin|token)\s*[=:]\s*)\S+", r"\1[REDACTED]"),  # credentials: never partial
]


def redact(text: str) -> str:
    for rx, rep in REDACT:
        text = re.sub(rx, rep, text)
    return text


# ---------- cluster validation ----------
STRONG = {"favicon", "tracker", "san", "apk_signer"}
WEAK = {"ip", "ns", "pattern"}  # handbook: NS pair / IP / ASN never alone; name pattern treated as weak to be safe


def cluster_valid(signals: set[str]) -> bool:
    """Member is valid with >=2 independent signal types, at least one strong. A weak signal never stands alone."""
    return len(signals) >= 2 and bool(signals & STRONG)
