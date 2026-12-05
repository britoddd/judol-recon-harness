"""Dossier PDF (text layer, reportlab) in the handbook example's section order. Writes claims.json with real page
numbers: the layout is rendered until the page of every evidence section is stable."""
import json
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Flowable, Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from . import claims as C
from . import vault
from .parsers import SECRET_KEY_RE, env_pairs

W = A4[0] - 36 * mm


def _font():
    cands = [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
             ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/consola.ttf")]
    for reg, bold, mono in cands:
        if all(Path(p).exists() for p in (reg, bold, mono)):
            for n, p in (("Body", reg), ("Body-Bold", bold), ("Mono", mono)):
                pdfmetrics.registerFont(TTFont(n, p))
            return "Body", "Body-Bold", "Mono"
    return "Helvetica", "Helvetica-Bold", "Courier"


F, FB, FM = _font()
S = {
    "h0": ParagraphStyle("h0", fontName=FB, fontSize=18, leading=22, spaceAfter=6),
    "h1": ParagraphStyle("h1", fontName=FB, fontSize=12.5, leading=16, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", fontName=F, fontSize=9, leading=12, spaceAfter=4),
    "small": ParagraphStyle("s", fontName=F, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#444444")),
    "cell": ParagraphStyle("c", fontName=F, fontSize=8, leading=10),
    "cellb": ParagraphStyle("cb", fontName=FB, fontSize=8, leading=10),
    "mono": ParagraphStyle("m", fontName=FM, fontSize=7.3, leading=9, backColor=colors.HexColor("#f4f4f4"),
                           borderPadding=4, spaceAfter=6),
}


def P(t, st="p"):
    return Paragraph(escape(str(t if t is not None else "-")), S[st])


def table(rows, widths=None, header=True):
    data = [[P(c, "cellb" if (header and i == 0) else "cell") if not isinstance(c, Flowable) else c for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8") if header else colors.white)]))
    return t


def kv(rows):
    return table([[k, v] for k, v in rows], [42 * mm, W - 42 * mm], header=False)


def mono(text, limit=60):
    lines = str(text).splitlines()[:limit]
    return Preformatted("\n".join(l[:115] for l in lines), S["mono"])


class Anchor(Flowable):
    """Zero-size marker that records the page it lands on."""
    def __init__(self, key, sink):
        super().__init__()
        self.key, self.sink, self.width, self.height = key, sink, 0, 0

    def draw(self):
        self.sink.setdefault(self.key, self.canv.getPageNumber())


def shot(domain, A, name, title):
    manual = vault.OUT / domain / "manual" / f"{name}.png"
    if manual.exists():
        from PIL import Image as PI
        w, h = PI.open(manual).size
        cap = table([[f"Screenshot | {title}", "Tangkapan manual dari browser asli: bar URL dan jam sistem terlihat, tidak diedit."]],
                    [55 * mm, W - 55 * mm], header=False)
        return [KeepTogether([Image(str(manual), width=W, height=min(W * h / w, 200 * mm), kind="proportional"), cap]), Spacer(1, 4)]
    s = next((x for x in A["screenshots"].get("shots", []) if x.get("name") == name and x.get("kind") == "viewport"
              and "error" not in x), None)
    if not s:
        return [P(f"[Screenshot {title} tidak tersedia]", "small")]
    f = vault.OUT / domain / s["file"]
    img = Image(str(f), width=W, height=W * 900 / 1440)
    cap = table([[f"Screenshot | {title}", f"URL: {s['final_url']}"],
                 [f"Diambil {s['captured_at_utc']} (UTC)", f"SHA-256 {s['sha256'][:16]}... | gambar tidak diedit; "
                  "headless tanpa bar URL, URL & waktu dari sidecar JSON; versi full-page di vault"]],
                [55 * mm, W - 55 * mm], header=False)
    return [KeepTogether([img, cap]), Spacer(1, 4)]


def story(domain, A, inp, claims, cj, pages, sink):
    st = []
    sec = lambda key, title: st.extend([CondPageBreak(60 * mm), Anchor(key, sink), P(title, "h1")])
    est = C.estimate(claims)
    live, dns_, who, tls = A["liveness"], A["dns"], A["whois"], A["tls"]
    leaf = tls.get("leaf") or {}
    cl = A["cluster"]

    # ---- cover ----
    st += [P("HACKATHON 303 | BERANTAS WEB ILEGAL DI INDO", "small"), P("Dossier Temuan", "h0"), P(domain, "h1")]
    st.append(kv([("Submission ID", cj["submission_id"]), ("Tim", inp.get("team")), ("Seed domain", domain),
                  ("Kategori", inp.get("category_claim")), ("Waktu temuan", inp.get("found_at")),
                  ("Waktu dossier", datetime.now().astimezone().isoformat(timespec="minutes")),
                  ("Klaster", f"{cl.get('size_with_seed', 1)} domain terverifikasi" if cl.get("approved") else "belum divalidasi"),
                  ("Klasifikasi data", "Publik (tidak ada data pribadi di luar nama pemilik rekening)")]))
    st.append(P("Ringkasan", "h1"))
    E = A.get("edits") or {}
    summ = E.get("summary") or A["classify"].get("summary_id") or auto_summary(domain, A)
    for para in str(summ).split(chr(10) * 2):
        st.append(P(para.strip()))
    if A["classify"].get("summary_id") and not E.get("summary"):
        st.append(P("Ringkasan disusun dengan bantuan DeepSeek (Netra) lalu diperiksa terhadap respons HTTP mentah.", "small"))
    st.append(P("Klaim item dan poin", "h1"))
    rows = [["item_code", "Dasar klaim", "Poin", "Kelas", "Bukti"]]
    for c in claims:
        pt, cls = C.ITEMS.get(c["item_code"], ("?", "?"))
        rows.append([c["item_code"], c["basis"], str(pt), cls, f"Hal. {pages.get(c['section'], '?')}"])
    rows.append(["Total (estimasi)", f"{est['raw']} poin; setelah cap {C.CAP_PER_CLUSTER}/klaster: "
                 f"{est['capped']} (ACT_* diambil tertinggi)", "", "", ""])
    st.append(table(rows, [36 * mm, W - 84 * mm, 12 * mm, 14 * mm, 22 * mm]))
    st.append(P(est["label"] + ". Model AI tidak menentukan skor.", "small"))
    st.append(P("Pernyataan integritas", "h1"))
    for line in ["Seluruh bukti diambil langsung dari situs dengan permintaan GET/HEAD saja. Tidak ada form yang dikirim, "
                 "tidak ada login, tidak ada transaksi.",
                 "Screenshot tidak diedit dan tidak ada elemen DOM yang dimodifikasi. URL dan waktu dicetak di luar gambar.",
                 "Data pribadi yang dicantumkan hanya nama pemilik rekening yang terpampang publik di halaman deposit. "
                 "Identitas pemain disamarkan.",
                 "Rahasia yang terekspos tidak pernah dipakai. Nilai rahasia lengkap disimpan di vault bukti lokal."]:
        st.append(P("• " + line))
    if E.get("notes"):
        st.append(P("Catatan tim", "h1"))
        for para in str(E["notes"]).split(chr(10) * 2):
            st.append(P(para.strip()))

    # ---- 1. claims.json ----
    st += [PageBreak(), P("1. Blok klaim terstruktur (claims.json)", "h1"),
           P("Blok berikut disalin persis dari claims.json yang dikirim bersama dossier."),
           mono(json.dumps(cj, indent=1, ensure_ascii=False), 90)]

    # ---- 2. live ----
    sec("live", "2. Bukti situs aktif saat diperiksa")
    g = live.get("get") or {}
    hl = [f"$ GET {live.get('final_url') or 'https://' + domain + '/'}", f"HTTP {g.get('status')}"]
    hl += [f"{k}: {v}" for k, v in (g.get("headers") or {}).items() if k.lower() != "set-cookie"]
    hl += [f"redirect: {u} -> {s}" for u, s in g.get("history", [])]
    hl += [f"$ dig +short A {domain}"] + dns_.get("A", []) + [f"$ dig +short NS {domain}"] + dns_.get("NS", [])
    st.append(mono("\n".join(hl), 30))
    fp = A["fingerprint"]
    st.append(kv([("Registrar", f"{who.get('registrar')} | abuse: {who.get('abuse_contact')}"),
                  ("Dibuat / diperbarui", f"{who.get('creation_date')} / {who.get('updated_date')}"),
                  ("MX / TXT", "; ".join(dns_.get("MX", []) + dns_.get("TXT", [])[:3]) or "-"),
                  ("Sertifikat TLS", f"{leaf.get('issuer')} | {leaf.get('not_before')} s/d {leaf.get('not_after')}"),
                  ("SAN", ", ".join(leaf.get("san", [])[:30]) or "-"),
                  ("Favicon mmh3", f"{A['favicon'].get('mmh3')} ({A['favicon'].get('url')})"),
                  ("Teknologi", f"server={fp.get('server')} cdn={fp.get('cdn')} generator={fp.get('generator')} "
                                f"tech={', '.join(fp.get('tech', []))}"),
                  ("IP / ASN", "; ".join(f"{a['ip']} {a.get('asn', '?')} {a.get('name', '')}" for a in A["archive"].get("asn", [])) or "-"),
                  ("Arsip urlscan", ((A["archive"].get("urlscan") or {}).get("permalink")) or "-"),
                  ("Arsip Wayback", ((A["archive"].get("wayback") or {}).get("url")) or "-")]))
    st += shot(domain, A, "home", "halaman utama, viewport 1440x900")

    # ---- 3. judol ----
    con = A["content"]
    sec("judol", "3. Elemen judi daring yang terverifikasi")
    st.append(kv([("Judul halaman", con.get("title")), ("Kata kunci", ", ".join(con.get("keywords", []))),
                  ("Tabel RTP", "ya" if con.get("has_rtp_table") else "tidak terdeteksi"),
                  ("Deposit / Withdraw", f"{'ya' if con.get('has_deposit') else '-'} / {'ya' if con.get('has_withdraw') else '-'}"),
                  ("Pasaran togel", ", ".join(con.get("pasaran", [])) or "-"),
                  ("Klasifikasi AI", f"{A['classify'].get('category')} — {'; '.join(A['classify'].get('reasons', [])[:3])}"
                   if A["classify"].get("category") else "tidak dipakai")]))
    st.append(P("Kutipan teks halaman (apa adanya):", "small"))
    st.append(mono(con.get("text_excerpt", "")[:900]))

    # ---- 4. cluster ----
    sec("cluster", "4. Klaster operator dan link alternatif")
    alt = A["altlinks"]
    if alt.get("mirrors"):
        st.append(kv([("Halaman link alternatif", alt["page"]), ("Mirror", ", ".join(alt["mirrors"]))]))
        st += shot(domain, A, "altlinks", "halaman link alternatif")
    if cl.get("approved"):
        st.append(P("Anggota divalidasi dengan minimal dua jenis sinyal independen, minimal satu sinyal kuat "
                    "(favicon, tracker, SAN). NS pair dan IP bersama adalah sinyal lemah dan tidak pernah berdiri sendiri."))
        rows = [["Domain", "Favicon mmh3", "Sinyal cocok", "Valid"],
                [domain + " (seed)", str(cl["seed_signals"].get("favicon")), "seed", "-"]]
        for m in cl["members"]:
            rows.append([m["domain"], str(m.get("favicon")), ", ".join(f"{k}" for k in m["signals"]) or "-",
                         "ya" if m["valid"] else "tidak"])
        st.append(table(rows, [55 * mm, 30 * mm, W - 100 * mm, 15 * mm]))
    else:
        st.append(P("Kandidat klaster belum divalidasi (butuh persetujuan pengguna). Tidak ada klaim klaster."))

    # ---- 5. payment ----
    sec("payment", "5. Instrumen pembayaran (halaman deposit publik)")
    pay, pp = A["payment"], C.payments(A)
    st.append(P(f"Sumber: {pay.get('url')} (HTTP {pay.get('status')}). Data terpampang terbuka; tidak ada login, "
                "tidak ada transaksi."))
    rows = [["Metode", "Detail", "Atas nama", "Kutipan / sumber"]]
    for k, label in (("bank", "Bank"), ("ewallet", "E-wallet")):
        for x in pp[k]:
            rows.append([f"{label} {x.get('provider')}", x["number"], x.get("owner") or "-", x.get("quote") or x.get("source", "")])
    for n in pp["qris_nmid"]:
        rows.append(["QRIS", f"NMID {n}", "-", "regex NMID pada teks halaman"])
    for x in pp["va"]:
        rows.append(["VA", x["number"], "-", f"prefix {x.get('prefix')}"])
    st.append(table(rows, [25 * mm, 38 * mm, 35 * mm, W - 98 * mm]) if len(rows) > 1 else P("Tidak ada instrumen terdeteksi."))
    ex = pay.get("extras") or {}
    st.append(kv([("Minimal deposit", ex.get("min_deposit") or "-"), ("Minimal withdraw", ex.get("min_withdraw") or "-"),
                  ("Jam layanan", ex.get("hours") or "-"),
                  ("Payment gateway", (inp.get("payment_gateway") + " (identifikasi tim, SEMI)") if inp.get("payment_gateway") else "belum diidentifikasi")]))
    st += shot(domain, A, "deposit", "halaman deposit")

    # ---- 6/7. ads + redirect ----
    ids, aud = A["trackers"].get("ids", {}), A["trackers"].get("audit", {})
    sec("ads", "6. Jaringan iklan dan pelacak")
    st.append(kv([("Google Analytics 4", ", ".join(ids.get("ga4", [])) or "-"), ("Universal Analytics", ", ".join(ids.get("ua", [])) or "-"),
                  ("Google Tag Manager", ", ".join(ids.get("gtm", [])) or "-"), ("Google AdSense", ", ".join(ids.get("adsense", [])) or "-"),
                  ("Meta Pixel", ", ".join(ids.get("meta_pixel", [])) or "-"),
                  ("Parameter afiliasi", ", ".join(aud.get("affiliate_params", [])) or "-"),
                  ("Tautan sponsored", str(aud.get("sponsored_links", 0))),
                  ("Play Store / APK", ", ".join(aud.get("play_store", []) + aud.get("apk_links", [])[:3]) or "-")]))
    sec("redirect", "7. Rantai pengalihan")
    for ch in A["redirects"].get("chains", []):
        lines = [f"{i + 1}) {h.get('url') or h.get('error')}" for i, h in enumerate(ch["hops"])]
        st.append(P(f"Mulai: {ch['start']} ({'iklan' if ch['is_ad'] else 'seed'})", "small"))
        st.append(mono("\n".join(lines)))

    # ---- 8. legal ----
    sec("legal", "8. Klaim legal yang tercantum")
    lc = con.get("legal_claims", [])
    st += [P("• " + s) for s in lc] if lc else [P("Tidak ada klaim lisensi yang terdeteksi.")]
    if lc:
        st.append(P("Ditandai sebagai klaim situs, belum dicocokkan dengan daftar publik regulator.", "small"))

    # ---- 9. deep ----
    sec("deep", "9. Pemeriksaan lebih dalam (daftar path terkurasi, GET saja)")
    rows = [["Target", "Status", "Keterangan"]]
    for r in A["paths"].get("results", []):
        rows.append([r["path"], str(r.get("status")), deep_note(domain, r, inp.get("env_show_secrets", False))])
    st.append(table(rows, [45 * mm, 15 * mm, W - 60 * mm]))
    for r in A["paths"].get("results", []):
        if r.get("exposure") == "log":
            st.append(P("Cuplikan log (tail, identitas pemain disamarkan):", "small"))
            st.append(mono("\n".join(r.get("excerpt", [])[-15:])))
    nf = A["nuclei"].get("findings")
    if nf:
        st.append(table([["Template nuclei (safe tags)", "Severity", "Matched"]] +
                        [[f["template"], f["severity"], f["matched"]] for f in nf[:25]], [60 * mm, 20 * mm, W - 80 * mm]))
    elif A["nuclei"].get("skipped"):
        st.append(P(f"nuclei: {A['nuclei']['skipped']}", "small"))

    # ---- 10-12 ----
    sec("actions", "10. Laporan dan tindakan")
    refs = [["Tiket abuse", t] for t in inp.get("ticket_ref_ids") or []] + [["Aduan Komdigi", t] for t in inp.get("aduan_ref_ids") or []]
    st.append(P("Draf laporan abuse dibuat otomatis (registrar, hosting/CDN, aduankonten) dan dikirim manual oleh tim."))
    if refs:
        st.append(table([["Jalur", "Nomor (persis seperti di situs asal)"]] + refs, [50 * mm, W - 50 * mm]))
    sec("effects", "11. Status efek pada saat submit")
    st.append(kv([("DNS", "Aktif, A record merespons" if dns_.get("A") else "Tidak ada A record"),
                  ("Situs", f"HTTP {g.get('status')}"), ("Item efek", "Tidak diklaim (belum ada perubahan status).")]))
    sec("closing", "12. Metode dan pernyataan penutup")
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
    st.append(P(f"{inp.get('team')} | {inp.get('contact')}", "small"))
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
    parts = [f"Situs {domain} " + ("menampilkan ciri judi daring" if con.get("judol_like") else "diperiksa")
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
        canv.setFont(F, 7.5)
        canv.drawString(18 * mm, A4[1] - 11 * mm, f"{cj['submission_id']} | {domain}")
        canv.drawRightString(A4[0] - 18 * mm, A4[1] - 11 * mm, f"Tim {inp.get('team')}")
        canv.drawString(18 * mm, 9 * mm, "Hackathon 303 | IMPHNEN")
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
