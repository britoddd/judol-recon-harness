"""Dossier PDF (text layer, reportlab) laid out like the handbook example (contoh-submission.pdf): serif type, centred
cover with a grey info box, ruled section headings, booktabs-style tables, framed screenshots with a caption band,
Indonesian dates in WIB. Writes claims.json with real page numbers: the layout is rendered until the page of every
evidence section is stable."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Flowable, HRFlowable, Image, KeepTogether, PageBreak, Paragraph,
                                Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)

from . import claims as C
from . import vault
from .parsers import SECRET_KEY_RE, env_pairs

W = A4[0] - 36 * mm
GREY = colors.HexColor("#efefef")
RULE = colors.HexColor("#222222")
MUTED = colors.HexColor("#8a8a8a")
LINK = colors.HexColor("#1a3c8c")

_FONT_SETS = [  # (regular, bold, italic, bold-italic, mono) — serif first, like the example
    ("/usr/share/fonts/truetype/liberation/LiberationSerif-{}.ttf", ("Regular", "Bold", "Italic", "BoldItalic"),
     "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
    ("/usr/share/fonts/truetype/freefont/FreeSerif{}.ttf", ("", "Bold", "Italic", "BoldItalic"),
     "/usr/share/fonts/truetype/freefont/FreeMono.ttf"),
    ("C:/Windows/Fonts/times{}.ttf", ("", "bd", "i", "bi"), "C:/Windows/Fonts/consola.ttf"),
]


def _font():
    for pat, sfx, mono_ in _FONT_SETS:
        files = [pat.format(s) for s in sfx] + [mono_]
        if all(Path(p).exists() for p in files):
            names = ("Body", "Body-Bold", "Body-Italic", "Body-BoldItalic", "Mono")
            for n, p in zip(names, files):
                pdfmetrics.registerFont(TTFont(n, p))
            registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-BoldItalic")
            return names
    return "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic", "Courier"


F, FB, FI, FBI, FM = _font()
S = {
    "event": ParagraphStyle("event", fontName=FB, fontSize=9.5, leading=13, alignment=TA_CENTER),
    "org": ParagraphStyle("org", fontName=F, fontSize=9.5, leading=13, alignment=TA_CENTER, spaceAfter=14),
    "title": ParagraphStyle("title", fontName=FB, fontSize=22, leading=26, alignment=TA_CENTER),
    "domain": ParagraphStyle("domain", fontName=F, fontSize=13, leading=17, alignment=TA_CENTER, spaceAfter=16),
    "h1": ParagraphStyle("h1", fontName=FB, fontSize=11.5, leading=14, spaceBefore=14, spaceAfter=0),
    "p": ParagraphStyle("p", fontName=F, fontSize=9.5, leading=12.5, spaceAfter=5),
    "note": ParagraphStyle("note", fontName=FI, fontSize=7.8, leading=10, spaceBefore=2, spaceAfter=4),
    "cell": ParagraphStyle("c", fontName=F, fontSize=8.8, leading=10.6),
    "cellb": ParagraphStyle("cb", fontName=FB, fontSize=8.8, leading=10.6),
    "cellr": ParagraphStyle("cr", fontName=F, fontSize=8.8, leading=10.6, alignment=TA_RIGHT),
    "cellbr": ParagraphStyle("cbr", fontName=FB, fontSize=8.8, leading=10.6, alignment=TA_RIGHT),
    "mono": ParagraphStyle("m", fontName=FM, fontSize=7.4, leading=9.2, spaceBefore=2, spaceAfter=8),
    "capb": ParagraphStyle("capb", fontName=FB, fontSize=10.5, leading=14, alignment=TA_CENTER),
    "cap": ParagraphStyle("cap", fontName=F, fontSize=8.6, leading=11, alignment=TA_CENTER),
    "capi": ParagraphStyle("capi", fontName=FI, fontSize=7.8, leading=10, alignment=TA_CENTER),
}
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
         "November", "Desember"]
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
WIB = timezone(timedelta(hours=7))
KATEGORI = {"judol": "Judi daring", "penipuan": "Penipuan", "ilegal_lain": "Ilegal lainnya", "tidak_yakin": "Tidak yakin"}


def tgl(iso, short=False) -> str:
    """ISO time -> '5 Desember 2026, 14:20 WIB' (short: '5 Des 2026 14:20 WIB'). Unparseable input is returned as is."""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(iso) if iso else "-"
    d = (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(WIB)
    return f"{d.day} {BLN[d.month - 1]} {d.year} {d:%H:%M} WIB" if short else \
        f"{d.day} {BULAN[d.month - 1]} {d.year}, {d:%H:%M} WIB"


_MOJIBAKE = re.compile(r"(?:Ã.|Â.|â€|ƒ|Æ){2,}")


def readable(text: str) -> tuple[str, int]:
    """Drop lines the site itself serves as mojibake (double-encoded UTF-8, e.g. a broken language menu): they carry
    no evidence and print as noise. Returns the text and how many lines were dropped, so the dossier can say so."""
    keep, dropped = [], 0
    for line in str(text).splitlines():
        if _MOJIBAKE.search(line):
            dropped += 1
        else:
            keep.append(line)
    return "\n".join(keep), dropped


def P(t, st="p"):
    return Paragraph(escape(str(t if t is not None else "-")), S[st])


def PM(markup, st="p"):
    """Paragraph from trusted markup (<b>, <i>, <font>) built here; evidence text must go through P() instead."""
    return Paragraph(markup, S[st])


def esc(t) -> str:
    return escape(str(t if t is not None else "-"))


def _booktabs(t, n_rows, header, extra=()):
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
             ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 1.6),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6), ("LINEABOVE", (0, 0), (-1, 0), 0.9, RULE),
             ("LINEBELOW", (0, n_rows - 1), (-1, n_rows - 1), 0.9, RULE)]
    if header:
        style += [("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE), ("TOPPADDING", (0, 0), (-1, 0), 3),
                  ("BOTTOMPADDING", (0, 0), (-1, 0), 3)]
    t.setStyle(TableStyle(style + list(extra)))
    return t


def table(rows, widths=None, header=True, right=()):
    """Booktabs table: rule above, rule under the header, rule at the end; no grid. `right`: right-aligned columns."""
    def cell(i, j, c):
        if isinstance(c, Flowable):
            return c
        bold = header and i == 0
        return P(c, ("cellbr" if bold else "cellr") if j in right else ("cellb" if bold else "cell"))
    data = [[cell(i, j, c) for j, c in enumerate(r)] for i, r in enumerate(rows)]
    return _booktabs(Table(data, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT"), len(data), header)


def kv(rows, label_w=42 * mm):
    return table([[k, v] for k, v in rows], [label_w, W - label_w], header=False)


def info_box(rows):
    """Cover box: grey panel, bold labels, no rules between rows (like the example's first page)."""
    data = [[P(k, "cellb"), P(v, "cell")] for k, v in rows]
    t = Table(data, colWidths=[48 * mm, W - 48 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREY), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#b5b5b5")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 0.6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                           ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, -1), (-1, -1), 5)]))
    return t


def heading(title):
    return [P(title, "h1"), HRFlowable(width="100%", thickness=0.5, color=RULE, spaceBefore=2, spaceAfter=7)]


def mono(text, limit=60, width=112):
    lines = str(text).splitlines()[:limit]
    return Preformatted("\n".join(l[:width] for l in lines), S["mono"])


def claims_block(cj: dict, width=100) -> str:
    """claims.json for the dossier, compact like the example: one claim per line, string lists packed onto lines.
    Never truncates a value: the block must match the submitted file."""
    def pack(key, vals, end):
        one = f' {json.dumps(key)}: {json.dumps(vals, ensure_ascii=False)}{end}'
        if len(one) <= width:
            return [one]
        out, cur = [f' {json.dumps(key)}: ['], "  "
        for i, v in enumerate(vals):
            item = json.dumps(v, ensure_ascii=False) + ("," if i < len(vals) - 1 else "")
            if len(cur) + len(item) + 1 > width and cur.strip():
                out.append(cur.rstrip())
                cur = "  "
            cur += item + " "
        out += [cur.rstrip(), " ]" + end]
        return out
    lines, items = ["{"], list(cj.items())
    for i, (k, v) in enumerate(items):
        end = "," if i < len(items) - 1 else ""
        if k == "claims" and isinstance(v, list):
            lines.append(f' "{k}": [')
            lines += ["  " + json.dumps(c, ensure_ascii=False) + ("," if j < len(v) - 1 else "") for j, c in enumerate(v)]
            lines.append(" ]" + end)
        elif isinstance(v, list) and all(isinstance(x, str) for x in v):
            lines += pack(k, v, end)
        else:
            lines.append(f' {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}{end}')
    return "\n".join(lines + ["}"])


class Anchor(Flowable):
    """Zero-size marker that records the page it lands on."""
    def __init__(self, key, sink):
        super().__init__()
        self.key, self.sink, self.width, self.height = key, sink, 0, 0

    def draw(self):
        self.sink.setdefault(self.key, self.canv.getPageNumber())


class ShotCounter:
    def __init__(self):
        self.n = 0

    def next(self) -> str:
        self.n += 1
        return f"{self.n:02d}"


def _frame(inner, height=None):
    """Grey framed panel holding an image and/or caption lines, like the example's screenshot boxes."""
    t = Table([[x] for x in inner], colWidths=[W], rowHeights=None if height is None else [height / len(inner)] * len(inner))
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREY), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#c4c4c4")),
                           ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                           ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 8)]))
    return t


def shot(domain, A, name, title, num: ShotCounter):
    n = num.next()
    manual = vault.OUT / domain / "manual" / f"{name}.png"
    if manual.exists():
        from PIL import Image as PI
        w, h = PI.open(manual).size
        img = Image(str(manual), width=W - 16, height=min((W - 16) * h / w, 190 * mm), kind="proportional")
        return [Spacer(1, 4), KeepTogether(_frame([img, P(f"Screenshot {n} | {title}", "cap"),
                P("Tangkapan manual dari browser asli | bar URL dan jam sistem terlihat pada gambar | tidak diedit", "capi")])),
                Spacer(1, 6)]
    s = next((x for x in A["screenshots"].get("shots", []) if x.get("name") == name and x.get("kind") == "viewport"
              and "error" not in x), None)
    if not s:
        return [Spacer(1, 4), _frame([P("[ SCREENSHOT TIDAK TERSEDIA ]", "capb"), P(f"Screenshot {n} | {title}", "cap"),
                                      P("Tambahkan tangkapan browser asli (bar URL dan jam terlihat) di folder manual/ "
                                        f"sebagai {name}.png, lalu bangun ulang dossier.", "capi")], height=34 * mm),
                Spacer(1, 6)]
    img = Image(str(vault.OUT / domain / s["file"]), width=W - 16, height=(W - 16) * 900 / 1440)
    return [Spacer(1, 4), KeepTogether(_frame([
        img, P(f"Screenshot {n} | {title}", "cap"),
        P(f"URL: {s['final_url']} | diambil {tgl(s['captured_at_utc'], short=True)} | SHA-256 {s['sha256'][:16]}… | "
          "tidak diedit; headless tanpa bar URL, URL dan waktu dari sidecar JSON", "capi")])), Spacer(1, 6)]


def story(domain, A, inp, claims, cj, pages, sink):
    st = []
    num = ShotCounter()

    def sec(key, title):
        st.extend([CondPageBreak(60 * mm), Anchor(key, sink), *heading(title)])

    est = C.estimate(claims)
    live, dns_, who, tls = A["liveness"], A["dns"], A["whois"], A["tls"]
    leaf = tls.get("leaf") or {}
    cl = A["cluster"]

    # ---- cover ----
    cat = inp.get("category_claim")
    st += [Spacer(1, 6), P("HACKATHON 303 | BERANTAS WEB ILEGAL DI INDO", "event"),
           P("IMPHNEN | didukung AMD dan Netra Runtime", "org"), P("Dossier Temuan", "title"), P(domain, "domain")]
    st.append(info_box([("Submission ID", cj["submission_id"]), ("Tim", inp.get("team")), ("Seed domain", domain),
                        ("Kategori", KATEGORI.get(cat, cat or "-")), ("Waktu temuan", tgl(inp.get("found_at"))),
                        ("Waktu submit", tgl(datetime.now(timezone.utc).isoformat())),
                        ("Klaster", f"{cl.get('size_with_seed', 1)} domain terverifikasi" if cl.get("approved") else "belum divalidasi"),
                        ("Klasifikasi data", "Publik (tidak ada data pribadi di luar nama pemilik rekening)")]))
    st += heading("Ringkasan")
    E = A.get("edits") or {}
    summ = E.get("summary") or A["classify"].get("summary_id") or auto_summary(domain, A)
    for para in str(summ).split(chr(10) * 2):
        st.append(P(para.strip()))
    if A["classify"].get("summary_id") and not E.get("summary"):
        st.append(P("Ringkasan disusun dengan bantuan DeepSeek (Netra) lalu diperiksa terhadap respons HTTP mentah.", "note"))
    st += heading("Klaim item dan poin")
    rows = [["item_code", "Dasar klaim", "Poin", "Bukti"]]
    for c in claims:
        pt, cls = C.ITEMS.get(c["item_code"], ("?", "?"))
        rows.append([c["item_code"], c["basis"] + (" (SEMI)" if cls == "SEMI" else ""), str(pt),
                     f"Hal. {pages.get(c['section'], '?')}"])
    n = len(rows)
    rows += [["", P("Total klaim (estimasi)", "cellbr"), P(str(est["raw"]), "cellbr"), ""],
             ["", P(f"Setelah cap {C.CAP_PER_CLUSTER} poin/klaster", "cellbr"), P(str(est["capped"]), "cellbr"), ""]]
    t = table(rows, [34 * mm, W - 74 * mm, 16 * mm, 24 * mm], right=(2,))
    t.setStyle(TableStyle([("LINEABOVE", (0, n), (-1, n), 0.5, RULE), ("TOPPADDING", (0, n), (-1, n), 3)]))
    st.append(t)
    over = est["raw"] > est["capped"]
    st.append(P(("Total di atas batas cap; skor yang berlaku mengikuti cap. " if over else "")
                + est["label"] + ". Model AI tidak menentukan skor.", "note"))
    st += heading("Pernyataan integritas")
    integrity = ["Seluruh bukti diambil langsung dari situs dengan permintaan GET/HEAD saja. Tidak ada form yang dikirim, "
                 "tidak ada login, tidak ada transaksi.",
                 "Screenshot tidak diedit dan tidak ada elemen DOM yang dimodifikasi. URL dan waktu dicetak di luar gambar.",
                 "Data pribadi yang dicantumkan hanya nama pemilik rekening yang terpampang publik di halaman deposit. "
                 "Identitas pemain disamarkan.",
                 "Rahasia yang terekspos tidak pernah dipakai. Nilai rahasia lengkap disimpan di vault bukti lokal."]
    if A["classify"].get("ai_used"):
        integrity.append("DeepSeek (Netra) digunakan untuk klasifikasi kategori, ekstraksi field pembayaran, dan penyusunan "
                         "ringkasan. Semua keluaran AI diverifikasi terhadap respons HTTP mentah.")
    for line in integrity:
        st.append(Paragraph(esc(line), S["p"], bulletText="•"))
    if E.get("notes"):
        st += heading("Catatan tim")
        for para in str(E["notes"]).split(chr(10) * 2):
            st.append(P(para.strip()))

    # ---- 1. claims.json ----
    st += [PageBreak(), *heading("1. Blok klaim terstruktur (claims.json)"),
           P("Blok berikut disalin persis dari claims.json yang dikirim bersama dossier. Pipeline panitia membandingkan "
             "setiap klaim dengan halaman bukti di dokumen ini."),
           mono(claims_block(cj), 140, width=200)]

    # ---- 2. live ----
    sec("live", "2. Bukti situs aktif saat diperiksa")
    st.append(P("Data berikut adalah hasil pengambilan tim pada waktu yang tercatat; panitia dapat mengambil ulang secara mandiri."))
    g = live.get("get") or {}
    hl = [f"$ GET {live.get('final_url') or 'https://' + domain + '/'}", f"HTTP {g.get('status')}"]
    hl += [f"{k}: {v}" for k, v in (g.get("headers") or {}).items() if k.lower() != "set-cookie"]
    hl += [f"redirect: {u} -> {s}" for u, s in g.get("history", [])]
    hl += ["", f"$ dig +short A {domain}"] + dns_.get("A", []) + [f"$ dig +short NS {domain}"] + dns_.get("NS", [])
    st.append(mono("\n".join(hl), 30))
    fp = A["fingerprint"]
    asn = A["archive"].get("asn", [])
    st.append(kv([("IP publik", ", ".join(dns_.get("A", [])) or "-"),
                  ("ASN", "; ".join(f"{a.get('asn', '?')} ({a.get('name', '').strip()})" for a in asn) or "-"),
                  ("Registrar", f"{who.get('registrar') or '-'} | {who.get('abuse_contact') or '-'}"),
                  ("Dibuat / diperbarui", f"{who.get('creation_date') or '-'} / {who.get('updated_date') or '-'}"),
                  ("MX / TXT", "; ".join(dns_.get("MX", []) + dns_.get("TXT", [])[:3]) or "-"),
                  ("Sertifikat TLS", f"{leaf.get('issuer') or '-'} | {leaf.get('not_before') or '-'} s/d {leaf.get('not_after') or '-'}"),
                  ("SAN", ", ".join(leaf.get("san", [])[:30]) or "-"),
                  ("Favicon mmh3", f"{A['favicon'].get('mmh3')} ({A['favicon'].get('url')})" if A["favicon"].get("mmh3") else "-"),
                  ("Teknologi", ", ".join(x for x in [fp.get("server"), fp.get("cdn"), fp.get("generator"), *fp.get("tech", [])] if x) or "-"),
                  ("Permalink arsip", ((A["archive"].get("urlscan") or {}).get("permalink"))
                   or ((A["archive"].get("wayback") or {}).get("url")) or "-")]))
    st += shot(domain, A, "home", "halaman utama, viewport 1440x900", num)

    # ---- 3. judol ----
    con = A["content"]
    sec("judol", "3. Elemen judi daring yang terverifikasi")
    st.append(kv([("Judul halaman", con.get("title")), ("Kata kunci promosi", ", ".join(f'"{k}"' for k in con.get("keywords", [])) or "-"),
                  ("Tabel RTP", "ya" if con.get("has_rtp_table") else "tidak terdeteksi"),
                  ("Deposit/Withdraw", f"deposit {'ya' if con.get('has_deposit') else 'tidak terdeteksi'}, "
                                       f"withdraw {'ya' if con.get('has_withdraw') else 'tidak terdeteksi'}"),
                  ("Pasaran togel", ", ".join(con.get("pasaran", [])) or "-"),
                  ("Klasifikasi AI", f"{A['classify'].get('category')}: {'; '.join(A['classify'].get('reasons', [])[:3])}"
                   if A["classify"].get("category") else "tidak dipakai"),
                  ("Posisi konten judol", {"main": "konten utama situs", "boilerplate": "hanya blok footer / partner / "
                   "widget (sisipan)", "none": "tidak ada"}.get(con.get("placement"), "-")
                   + (f"; {con.get('gambling_anchors_main', 0)} tautan judi di konten utama, "
                      f"{con.get('gambling_anchors_chrome', 0)} di footer/sidebar" if con.get("placement") else ""))]))
    crawled = [p for p in con.get("crawl", []) if "skipped" not in p]
    if crawled:
        st.append(P("Halaman judi satu klik di bawah beranda (GET, domain seed saja; tautan keluar afiliasi tidak diikuti):", "note"))
        st.append(table([["Halaman", "Kata kunci", "Metode bayar disebut", "Min. deposit"]] + [
            [p["url"], ", ".join(p.get("keywords", [])[:5]) or "-", ", ".join(sorted(p.get("mentions") or {})) or "-",
             (p.get("extras") or {}).get("min_deposit") or "-"] for p in crawled],
            [60 * mm, 45 * mm, W - 135 * mm, 30 * mm]))
        st += shot(domain, A, "guide", "halaman panduan judi di domain seed", num)
    excerpt, dropped = readable(con.get("text_excerpt", "")[:1200])
    if excerpt.strip():
        st.append(P("Kutipan teks halaman (apa adanya):", "note"))
        st.append(mono(excerpt[:900], 25))
        if dropped:
            st.append(P(f"{dropped} baris berisi karakter rusak dari situs (encoding ganda) tidak ditampilkan; teks lengkap ada di vault.", "note"))

    # ---- 4. cluster ----
    sec("cluster", "4. Klaster operator dan link alternatif")
    alt = A["altlinks"]
    if alt.get("mirrors"):
        st.append(kv([("Halaman link alternatif", alt["page"]), ("Mirror", ", ".join(alt["mirrors"]))]))
        st += shot(domain, A, "altlinks", "halaman link alternatif", num)
    if alt.get("hreflang"):
        st.append(kv([("Jaringan hreflang", f"{len(alt['hreflang'])} domain dinyatakan sebagai versi bahasa: "
                                            + ", ".join(alt["hreflang"][:25]) + ". Kandidat klaster, bukan bukti klaster.")]))
    if cl.get("approved"):
        st.append(P("Pengelompokan memakai minimal dua jenis sinyal independen, minimal satu sinyal kuat (favicon, tracker, "
                    "SAN). Tidak ada klaster yang dibentuk dari satu sinyal tunggal."))
        rows = [["Domain", "Favicon mmh3", "Sinyal cocok", "Valid"],
                [domain + " (seed)", str(cl["seed_signals"].get("favicon")), "seed", "-"]]
        for m in cl["members"]:
            rows.append([m["domain"], str(m.get("favicon")), ", ".join(f"{k}" for k in m["signals"]) or "-",
                         "ya" if m["valid"] else "tidak"])
        st.append(table(rows, [55 * mm, 30 * mm, W - 100 * mm, 15 * mm]))
        st.append(P("Peringatan metodologis: NS pair dan IP bersama dipakai sebagai sinyal kelas lemah, bukan bukti tunggal.", "note"))
    else:
        st.append(P("Kandidat klaster belum divalidasi (butuh persetujuan pengguna). Tidak ada klaim klaster."))

    # ---- 5. payment ----
    sec("payment", "5. Instrumen pembayaran (halaman deposit publik)")
    pay, pp = A["payment"], C.payments(A)
    st.append(P(f"Sumber: {pay.get('url') or '-'} (HTTP {pay.get('status')}). Seluruh data di bawah terpampang terbuka; "
                "tidak diperlukan login, tidak ada transaksi."))
    rows = [["Metode", "Detail terpampang", "Atas nama", "Catatan"]]
    for k, label in (("bank", "Bank"), ("ewallet", "E-wallet")):
        for x in pp[k]:
            rows.append([label, f"{x.get('provider') or ''} {x['number']}".strip(), x.get("owner") or "-",
                         x.get("quote") or x.get("source", "")])
    for n_ in pp["qris_nmid"]:
        rows.append(["QRIS", f"NMID {n_}", "-", "NMID pada teks halaman"])
    for x in pp["va"]:
        rows.append(["VA", x["number"], "-", f"Prefix {x.get('prefix')}"])
    for name, m in sorted((pay.get("mentions") or {}).items()):
        rows.append([{"bank": "Bank", "ewallet": "E-wallet", "qris": "QRIS", "va": "VA"}.get(m.get("kind"), "-") + " (disebut)",
                     name.upper(), "-", f"\"{m.get('quote', '')[:110]}\" ({m.get('url', '-')})"])
    st.append(table(rows, [22 * mm, 44 * mm, 40 * mm, W - 106 * mm]) if len(rows) > 1 else P("Tidak ada instrumen terdeteksi."))
    if pay.get("mentions"):
        st.append(P("Baris '(disebut)': nama metode pembayaran yang tercantum di halaman, dicocokkan dengan daftar tetap "
                    "(regex, bukan AI). Tanpa nomor rekening; tidak dipakai sebagai klaim PAY_*.", "note"))
    st += shot(domain, A, "deposit", "halaman deposit, daftar metode dan nomor rekening", num)
    ex = pay.get("extras") or {}
    st.append(kv([("Minimal deposit", ex.get("min_deposit") or "-"), ("Minimal withdraw", ex.get("min_withdraw") or "-"),
                  ("Jam layanan", ex.get("hours") or "-"),
                  ("Payment gateway", (inp.get("payment_gateway") + ". Identifikasi ini klaim tim dan ditandai SEMI, bukan AUTO.")
                   if inp.get("payment_gateway") else "belum diidentifikasi")]))
    st.append(P("Nama pemilik rekening adalah data yang memang dipublikasikan situs. NIK dan nomor HP pemain tidak "
                "dicantumkan di mana pun dalam dossier ini.", "note"))

    # ---- 6/7. ads + redirect ----
    ids, aud = A["trackers"].get("ids", {}), A["trackers"].get("audit", {})
    sec("ads", "6. Jaringan iklan dan pelacak")
    st.append(kv([("Google Analytics 4", ", ".join(ids.get("ga4", [])) or "-"), ("Universal Analytics", ", ".join(ids.get("ua", [])) or "-"),
                  ("Google Tag Manager", ", ".join(ids.get("gtm", [])) or "-"), ("Google AdSense", ", ".join(ids.get("adsense", [])) or "-"),
                  ("Meta Pixel", ", ".join(ids.get("meta_pixel", [])) or "-"),
                  ("Parameter afiliasi", ", ".join(aud.get("affiliate_params", [])) or "-"),
                  ("Tautan sponsored", str(aud.get("sponsored_links", 0))),
                  ("Play Store / APK", ", ".join(aud.get("play_store", []) + aud.get("apk_links", [])[:3]) or "-")]))
    chains = A["redirects"].get("chains", [])
    hops = max((len(ch["hops"]) for ch in chains), default=0)
    sec("redirect", f"7. Rantai pengalihan ({hops} hop)" if hops else "7. Rantai pengalihan")
    for ch in chains:
        lines = [f"{i + 1}) {h.get('url') or h.get('error')}" for i, h in enumerate(ch["hops"])]
        st.append(P(f"Mulai: {ch['start']} ({'iklan' if ch['is_ad'] else 'seed'})", "note"))
        st.append(mono("\n".join(lines)))
    if not chains:
        st.append(P("Tidak ada rantai pengalihan yang tercatat."))

    # ---- 8. legal ----
    sec("legal", "8. Klaim legal yang tercantum")
    lc = [s for s in (readable(x)[0] for x in con.get("legal_claims", [])) if s.strip()]
    st += [Paragraph(esc(s), S["p"], bulletText="•") for s in lc] if lc else [P("Tidak ada klaim lisensi yang terdeteksi.")]
    if lc:
        st.append(P("Ditandai sebagai klaim situs, belum dicocokkan dengan daftar publik regulator; bukan pelanggaran.", "note"))

    # ---- 9. deep ----
    sec("deep", "9. Pemeriksaan lebih dalam (daftar path terkurasi, GET saja)")
    rows = [["Target", "Status", "Keterangan"]]
    for r in A["paths"].get("results", []):
        rows.append([r["path"], str(r.get("status")), deep_note(domain, r, inp.get("env_show_secrets", False))])
    st.append(table(rows, [45 * mm, 15 * mm, W - 60 * mm]))
    for r in A["paths"].get("results", []):
        if r.get("exposure") == "log":
            st.append(mono("\n".join(r.get("excerpt", [])[-15:])))
            st.append(P("Cuplikan log (tail); identitas pemain disamarkan.", "note"))
    nf = A["nuclei"].get("findings")
    if nf:
        st.append(Spacer(1, 6))
        st.append(table([["Template nuclei (safe tags)", "Severity", "Matched"]] +
                        [[f["template"], f["severity"], f["matched"]] for f in nf[:25]], [60 * mm, 20 * mm, W - 80 * mm]))
    elif A["nuclei"].get("skipped"):
        st.append(P(f"nuclei: {A['nuclei']['skipped']}", "note"))

    # ---- 10-12 ----
    sec("actions", "10. Laporan dan tindakan yang sudah dijalankan")
    refs = [["Abuse hosting/registrar", t] for t in inp.get("ticket_ref_ids") or []] + \
           [["Aduan Komdigi", t] for t in inp.get("aduan_ref_ids") or []]
    if refs:
        st.append(table([["Jalur", "Ref ID (persis seperti di situs asal)"]] + refs, [55 * mm, W - 55 * mm]))
    st.append(P("Draf laporan abuse (registrar, hosting/CDN, aduankonten) dibuat otomatis dan dikirim manual oleh tim."
                + ("" if refs else " Belum ada nomor tiket yang dicatat; tidak ada klaim ACT_*."), "note"))
    sec("effects", "11. Status efek pada saat submit")
    st.append(kv([("DNS", "Aktif, A record merespons. Belum NXDOMAIN." if dns_.get("A") else "Tidak ada A record."),
                  ("Situs", f"HTTP {g.get('status')}"), ("Safe Browsing / indeks", "Tidak diperiksa otomatis; tidak diklaim.")]))
    st.append(P("Item efek tidak diklaim pada submit karena belum ada perubahan status.", "note"))
    sec("closing", "12. Metode dan catatan penutup")
    cls = A["classify"]
    if cls.get("ai_used"):
        v = cls.get("verified", {})
        st.append(P(f"Penggunaan AI ({cls['ai_used']}): klasifikasi kategori halaman (hasil: {cls.get('category')}), ekstraksi field "
                    f"pembayaran dari halaman deposit ({len(v.get('payment', []))} field lolos verifikasi), ekstraksi kata kunci dan "
                    f"klaim legal, serta penyusunan ringkasan. Setiap keluaran AI dicocokkan dengan respons HTTP mentah; keluaran "
                    f"yang tidak ditemukan di respons mentah dibuang ({len(cls.get('rejected', {}).get('payment', []))} field "
                    "pembayaran, " f"{len(cls.get('rejected', {}).get('keywords', []))} kata kunci). AI tidak menentukan skor."))
    st.append(kv([("Alat", ", ".join(cj["tools_used"])), ("AI", ", ".join(cj["ai_used"]) or "tidak dipakai"),
                  ("Batas", "GET/HEAD saja; tanpa fuzzing, brute-force, eksploit, login, atau pengiriman form."),
                  ("User-Agent", ua_note(A["liveness"])),
                  ("Log permintaan", "requests.log di vault mencatat metode, URL, status, dan mode User-Agent setiap permintaan.")]))
    st.append(Spacer(1, 6))
    st.append(PM("<b>Pernyataan penutup.</b> Kami menyatakan seluruh bukti dalam dossier ini diambil langsung dari situs dan "
                 "dilampirkan lengkap, tanpa ada temuan yang dipotong atau diubah. Artefak mentah (respons HTTP, header, "
                 "tangkapan layar resolusi penuh) tersedia sesuai permintaan."))
    st.append(Spacer(1, 4))
    st.append(P(" | ".join(x for x in [inp.get("team"), inp.get("contact"),
                                       tgl(datetime.now(timezone.utc).isoformat()).split(",")[0]] if x), "cellr"))
    return st


def deep_note(domain, r, show_secrets=False):
    k = r.get("exposure")
    if k == "env":
        body = (vault.OUT / domain / r["raw"]).read_text(encoding="utf-8", errors="replace") if r.get("raw") else ""
        pairs = env_pairs(body)
        shown = [f"{n}={'[nilai lengkap di vault]' if SECRET_KEY_RE.search(n) and not show_secrets else v[:60]}" for n, v in pairs[:25]]
        return f"Dapat dibaca, {len(pairs)} variabel: " + "; ".join(shown)
    if k:
        return f"Terekspos ({k}). {r.get('quote', '')[:150]}"
    return (r.get("quote") or "Tidak terbuka, tidak diklaim.")[:200]


def ua_note(live: dict) -> str:
    """Methodology line: which User-Agent the harness used and, in browser mode, the proof of why."""
    ua = live.get("user_agent") or "-"
    if live.get("ua_mode") != "browser":
        return f"Mengidentifikasi harness: {ua}"
    chk = live.get("ua_check") or {}
    why = (f" Alasan: situs menolak klien riset yang mengidentifikasi diri (User-Agent harness: HTTP "
           f"{chk.get('identified_ua_status')}; User-Agent browser: HTTP {chk.get('browser_ua_status')}).") if chk else ""
    return f"User-Agent browser standar: {ua}." + why + " Tetap GET/HEAD saja, tanpa login atau pengiriman form."


def auto_summary(domain, A):
    con, p = A["content"], C.payments(A)
    parts = [f"Situs {domain} " + ("menampilkan ciri judi daring" if C.rule_judol(con) else "diperiksa")
             + (f" dengan kata kunci {', '.join(con.get('keywords', [])[:5])}." if con.get("keywords") else ".")]
    n = sum(len(v) for v in p.values())
    if n:
        parts.append(f"Halaman deposit memuat {n} instrumen pembayaran.")
    if A["cluster"].get("validated"):
        parts.append(f"Situs terhubung ke {len(A['cluster']['validated'])} domain lain melalui sinyal bersama.")
    return " ".join(parts)


def render(path, domain, A, inp, claims, cj, pages, total):
    sink = {}

    def deco(canv, doc):
        canv.saveState()
        canv.setFont(F, 8)
        top = A4[1] - 11 * mm
        canv.drawString(18 * mm, top, f"{cj['submission_id']} | {domain}")
        canv.drawRightString(A4[0] - 18 * mm, top, f"Tim {inp.get('team')}")
        canv.setLineWidth(0.4)
        canv.line(18 * mm, top - 2.2 * mm, A4[0] - 18 * mm, top - 2.2 * mm)
        canv.setFillColor(MUTED)
        canv.drawString(18 * mm, 9 * mm, f"Hackathon 303 | IMPHNEN | IMPHNEN {datetime.now(WIB).year}")
        canv.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Halaman {doc.page} / {total or '?'}")
        canv.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=15 * mm, title=f"Dossier {domain}", author=str(inp.get("team")))
    doc.build(story(domain, A, inp, claims, cj, pages, sink), onFirstPage=deco, onLaterPages=deco)
    return sink, doc.page


def build(domain, inp, write_pdf=True):
    A = C.gather(domain)
    inp = C.resolve(inp, A)
    A["edits"] = vault.load(domain, "edits", {}) or {}  # team's manual text, kept across rebuilds
    claims = C.derive(A, inp)
    for c in claims:
        c["basis"] = (A["edits"].get("basis") or {}).get(c["item_code"]) or c["basis"]
    out = vault.ddir(domain)
    pdf = out / ("dossier.pdf" if write_pdf else ".layout.pdf")
    pages, total = {}, 0
    for _ in range(5):  # converge page numbers
        cj = C.claims_json(A, inp, claims, pages)
        new_pages, new_total = render(pdf, domain, A, inp, claims, cj, pages, total)
        if new_pages == pages and new_total == total:
            break
        pages, total = new_pages, new_total
    cj = C.claims_json(A, inp, claims, pages)
    (out / "claims.json").write_text(json.dumps(cj, indent=2, ensure_ascii=False), encoding="utf-8")
    if not write_pdf:
        pdf.unlink(missing_ok=True)
    return cj, C.estimate(claims), pdf
