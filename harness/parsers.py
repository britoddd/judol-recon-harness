"""Pure parsers. No network. Each one has a test in tests/test_parsers.py."""
import base64
import html as htmllib
import re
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
    }


GENERIC_TOKENS = {"slot", "gacor", "login", "link", "alt", "alternatif", "daftar", "togel", "rtp", "apk", "resmi",
                  "online", "situs", "maxwin", "bet", "win", "www", "app", "official", "game", "games", "vip", "contoh"}


def name_pattern(a: str, b: str) -> list[str]:
    """'pola seri': shared distinctive tokens in two registered domains (e.g. slot123-login.com ~ slot123-rtp.net)."""
    tok = lambda d: {t for t in re.split(r"[^a-z0-9]+", d.lower().split(".")[0]) if len(t) >= 4 and t not in GENERIC_TOKENS}
    return sorted(tok(a) & tok(b))


def pay_extras(text: str) -> dict:
    """PAY_MAP extras: minimum deposit / withdraw and operating hours, quoted from the page."""
    q = lambda rx: (m.group(0).strip() if (m := re.search(rx, text, re.I)) else None)
    return {
        "min_deposit": q(r"min(?:imal|\.)?\s*(?:deposit|depo)\W{0,15}(?:rp\.?\s?)?[\d.,]+\s*(?:rb|ribu|k)?"),
        "min_withdraw": q(r"min(?:imal|\.)?\s*(?:withdraw|wd|penarikan)\W{0,15}(?:rp\.?\s?)?[\d.,]+\s*(?:rb|ribu|k)?"),
        "hours": q(r"(?:online|layanan|buka|jam operasional|live chat)\W{0,20}24\s*jam|24\s*jam\s*(?:nonstop|online)?"),
    }


# ---------- judol content signals ----------
KEYWORDS = [
    "slot gacor", "gacor", "maxwin", "rtp", "togel", "toto", "judi", "kasino", "casino", "sportsbook",
    "sabung ayam", "scatter", "bonus new member", "deposit", "withdraw", "wd", "depo", "pragmatic",
    "pg soft", "pgsoft", "habanero", "live casino", "tembak ikan", "bandar", "agen slot", "situs slot",
]
PASARAN = ["singapore", "sgp", "hongkong", "hk", "sydney", "sdy", "macau", "cambodia", "taiwan", "china", "japan"]


def content_signals(text: str) -> dict:
    t = text.lower()
    kw = [k for k in KEYWORDS if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", t)]
    pas = [p for p in PASARAN if re.search(rf"(?<![a-z]){p}(?![a-z])", t)] if "togel" in t or "pasaran" in t else []
    rtp_pct = re.findall(r"\b\d{2}(?:[.,]\d{1,2})?\s?%", text)
    return {
        "keywords": kw,
        "has_rtp_table": "rtp" in kw and len(rtp_pct) >= 3,
        "has_deposit": "deposit" in kw or "depo" in kw,
        "has_withdraw": "withdraw" in kw or "wd" in kw,
        "pasaran": pas,
        "judol_like": len(kw) >= 3 and ("deposit" in kw or "depo" in kw or "slot gacor" in kw or "togel" in kw),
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
BANKS = ["BCA", "BRI", "BNI", "MANDIRI", "CIMB", "DANAMON", "PERMATA", "BSI", "BTN", "JAGO", "SEABANK", "MAYBANK", "PANIN", "OCBC"]
EWALLETS = ["DANA", "OVO", "GOPAY", "LINKAJA", "SHOPEEPAY"]
_NUM = r"(\d[\d .-]{6,24}\d)"
_OWNER = r"(?:a/n|a\.n\.?|atas nama|nama rekening|account name)[ \t]*[:\-]?[ \t]*([A-Za-z][\w .,'&-]{1,60}?)[ \t]*(?=\||\n|$)"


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
    return out


def number_in(num: str, raw: str) -> bool:
    """Verification against raw response: digits must appear contiguously in the digit stream or the text."""
    d = _digits(num)
    return bool(d) and (d in _digits(raw) or d in re.sub(r"[\s.-]", "", raw))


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
