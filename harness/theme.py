"""Geist (Vercel) look shared by the home, run and dashboard pages; the chat page carries the same tokens.
Fonts come from /static when served by `make serve`; an offline dashboard.html falls back to system fonts."""
from html import escape as e

CSS = r"""
@font-face{font-family:"Geist";src:url(/static/fonts/Geist-Variable.woff2) format("woff2");font-weight:100 900;font-display:swap}
@font-face{font-family:"Geist Mono";src:url(/static/fonts/GeistMono-Variable.woff2) format("woff2");font-weight:100 900;font-display:swap}
:root{--bg-100:#0a0a0a;--bg-200:#000;--gray-100:#1a1a1a;--gray-200:#1f1f1f;--gray-300:#292929;--gray-500:#454545;
--gray-700:#8f8f8f;--gray-900:#a1a1a1;--gray-1000:#ededed;--alpha-200:rgba(255,255,255,.06);--alpha-400:rgba(255,255,255,.145);
--blue:#52a8ff;--green:#62c073;--amber:#f5a524;--red:#ff6166;--pink:#f75f8f;--teal:#0ac7b4;--r-sm:6px;--r-md:8px;--r-lg:12px;
--sans:"Geist",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"Geist Mono",ui-monospace,SFMono-Regular,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg-200);color:var(--gray-1000);font:14px/1.6 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--gray-1000);text-decoration:underline;text-decoration-color:var(--gray-500);text-underline-offset:3px;transition:text-decoration-color .15s}
a:hover{text-decoration-color:var(--gray-1000)}
:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:var(--r-sm)}

/* top bar */
.top{position:sticky;top:0;z-index:5;height:56px;display:flex;align-items:center;gap:12px;padding:0 20px;
 border-bottom:1px solid var(--alpha-400);background:rgba(10,10,10,.85);backdrop-filter:saturate(180%) blur(8px)}
.logo{width:22px;height:22px;flex:none}.crumb{display:flex;align-items:center;gap:10px;min-width:0;font-weight:500}
.crumb a{text-decoration:none}.crumb .sl{color:var(--gray-500);font-size:20px;font-weight:200}
.crumb .seed{font:500 14px var(--mono);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.badge{font:500 11px var(--mono);color:var(--gray-900);border:1px solid var(--alpha-400);border-radius:999px;padding:1px 8px;white-space:nowrap}
.top nav{margin-left:auto;display:flex;gap:2px}
.top nav a{text-decoration:none;color:var(--gray-900);padding:6px 10px;border-radius:var(--r-sm);transition:background .15s,color .15s}
.top nav a:hover,.top nav a[aria-current]{color:var(--gray-1000);background:var(--gray-100)}

/* page */
.wrap{max-width:1200px;margin:0 auto;padding:40px 24px 64px}
.head{display:flex;flex-wrap:wrap;gap:16px 32px;align-items:flex-end;justify-content:space-between;
 padding-bottom:28px;margin-bottom:28px;border-bottom:1px solid var(--alpha-400)}
h1{margin:0;font:600 32px/1.2 var(--sans);letter-spacing:-.04em;word-break:break-all}h1.mono{font:600 28px/1.2 var(--mono);letter-spacing:-.02em}
.sub{margin:6px 0 0;color:var(--gray-900);font-size:14px;max-width:640px}
h2{margin:0 0 4px;font:600 16px/1.4 var(--sans);letter-spacing:-.01em}
.card>h2+.help,.card>h2+.empty{margin-bottom:14px}
.k{font:500 12px var(--mono);color:var(--gray-700);text-transform:uppercase;letter-spacing:.04em}
.grid{display:grid;gap:16px}.g2{grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr))}
.g-run{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}.g-run .side{position:sticky;top:76px}
@media(max-width:900px){.g-run{grid-template-columns:1fr}.g-run .side{position:static}}
.card{background:var(--bg-100);border:1px solid var(--alpha-400);border-radius:var(--r-lg);padding:20px;min-width:0}
.card.flush{padding:0;overflow:hidden}.card.flush>h2{padding:20px 20px 0}.card.flush>.help{padding:0 20px}
.foot{display:flex;flex-wrap:wrap;align-items:center;gap:12px;justify-content:space-between;margin:20px -20px -20px;padding:12px 20px;
 border-top:1px solid var(--alpha-400);background:var(--bg-200);border-radius:0 0 var(--r-lg) var(--r-lg)}
hr{border:0;border-top:1px solid var(--alpha-400);margin:20px -20px}

/* forms */
label{display:block;font-size:13px;font-weight:500;color:var(--gray-900);margin:16px 0 6px}form>label:first-of-type{margin-top:0}
.help{font-size:13px;color:var(--gray-700);margin:6px 0 0}
input[type=text],input[type=email],select,textarea{width:100%;background:var(--bg-200);color:var(--gray-1000);border:1px solid var(--alpha-400);
 border-radius:var(--r-sm);padding:0 12px;height:40px;font:14px var(--sans);transition:border-color .15s,box-shadow .15s}
textarea{height:auto;padding:10px 12px;font:13px/1.5 var(--mono);min-height:72px;resize:vertical}
input::placeholder,textarea::placeholder{color:var(--gray-700)}
input:hover,select:hover,textarea:hover{border-color:var(--gray-500)}
input:focus,select:focus,textarea:focus{outline:0;border-color:var(--gray-900);box-shadow:0 0 0 3px rgba(255,255,255,.12)}
.check{display:flex;gap:10px;align-items:flex-start;font-weight:400;font-size:14px;color:var(--gray-1000)}
.check input{margin-top:5px;accent-color:#ededed}
fieldset{border:0;padding:0;margin:0}legend{font:500 12px var(--mono);color:var(--gray-700);text-transform:uppercase;letter-spacing:.04em;
 padding:0;margin:24px 0 2px}
.btns{display:flex;flex-wrap:wrap;gap:8px}.btns.mt{margin-top:16px}
button{height:36px;padding:0 14px;border-radius:var(--r-sm);font:500 14px var(--sans);cursor:pointer;display:inline-flex;align-items:center;gap:6px;
 border:1px solid var(--alpha-400);background:var(--bg-100);color:var(--gray-1000);transition:background .15s,border-color .15s,transform .1s}
button:hover{background:var(--gray-100)}button:active{transform:scale(.98)}
button.primary{background:var(--gray-1000);color:var(--bg-200);border-color:var(--gray-1000)}button.primary:hover{background:#cfcfcf}
button:disabled{opacity:.4;cursor:not-allowed;transform:none}
.msg{font-size:13px;min-height:1.2em;color:var(--gray-900)}.msg.ok{color:var(--green)}.msg.err{color:var(--red)}

/* data */
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font:500 12px var(--sans);color:var(--gray-900);padding:8px 12px;background:var(--bg-200);border-bottom:1px solid var(--alpha-400)}
td{padding:10px 12px;border-bottom:1px solid var(--alpha-400);vertical-align:top;overflow-wrap:anywhere}tr:last-child td{border-bottom:0}
tbody tr{transition:background .15s}tbody tr:has(td):hover{background:var(--alpha-200)}
.tbl{border:1px solid var(--alpha-400);border-radius:var(--r-md);overflow:auto}
.mono,.code{font-family:var(--mono);font-size:13px}.code{white-space:nowrap}.num{font-family:var(--mono);text-align:right;white-space:nowrap;
 font-variant-numeric:tabular-nums}.dim{color:var(--gray-900)}.wrapc{word-break:break-all;font:12.5px var(--mono)}
.pill{display:inline-flex;align-items:center;gap:5px;font:500 12px var(--sans);height:22px;padding:0 9px;border-radius:999px;white-space:nowrap;
 border:1px solid transparent}.pill svg{width:12px;height:12px}
.pill.ok,.pill.done{color:var(--green);background:rgba(98,192,115,.1);border-color:rgba(98,192,115,.2)}
.pill.warn,.pill.run{color:var(--amber);background:rgba(245,165,36,.1);border-color:rgba(245,165,36,.2)}
.pill.err,.pill.fail{color:var(--red);background:rgba(255,97,102,.1);border-color:rgba(255,97,102,.2)}
.pill.idle{color:var(--gray-900);background:var(--gray-100);border-color:var(--alpha-400)}
.pill.run:before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor;animation:pulse 1.2s ease-in-out infinite}
@keyframes pulse{50%{opacity:.25}}
.empty{color:var(--gray-700);font-size:14px;margin:0}
pre#log{background:var(--bg-200);border:1px solid var(--alpha-400);border-radius:var(--r-md);padding:12px 14px;font:12.5px/1.6 var(--mono);
 height:420px;overflow:auto;white-space:pre-wrap;word-break:break-all;margin:0;color:var(--gray-900)}
.links{display:flex;flex-wrap:wrap;gap:6px}
.links a{text-decoration:none;font:13px var(--mono);border:1px solid var(--alpha-400);border-radius:var(--r-sm);padding:4px 10px;
 transition:background .15s,border-color .15s}.links a:hover{background:var(--gray-100);border-color:var(--gray-500)}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

LOGO = ('<svg class=logo viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="1" width="22" height="22" rx="6" fill="#ededed"/>'
        '<circle cx="11" cy="11" r="4.5" fill="none" stroke="#000" stroke-width="2"/><path d="m14.5 14.5 4 4" stroke="#000" '
        'stroke-width="2.2" stroke-linecap="round"/></svg>')


def top(seed: str = "", here: str = "") -> str:
    """Top bar: logo / seed crumb, and the page links (the current one marked)."""
    crumb = f'<a href="/">{LOGO}</a><a href="/">Judol recon</a>'
    if seed:
        crumb += f'<span class=sl>/</span><span class=seed>{e(seed)}</span>'
    nav = []  # the logo and "Judol recon" already lead to the Seeds page
    if seed:
        nav += [("Run", f"/seed/{e(seed)}", "run"), ("Dashboard", f"/{e(seed)}/dashboard.html", "dash"),
                ("DeepSeek", f"/chat/{e(seed)}", "chat")]
    links = "".join(f'<a href="{u}"{" aria-current=page" if k == here else ""}>{t}</a>' for t, u, k in nav)
    return f'<header class=top><div class=crumb>{crumb}</div><span class=badge>read-only</span><nav>{links}</nav></header>'

CSS += r"""
.card:has(>.foot){display:flex;flex-direction:column}.card>.foot{margin-top:auto}.card>:nth-last-child(2){margin-bottom:20px}
.card>h2+fieldset{margin-top:16px}
fieldset+fieldset{margin-top:28px;padding-top:22px;border-top:1px solid var(--alpha-400)}
legend{float:left;width:100%;margin:0 0 10px}legend+*{clear:both}
@media(max-width:640px){.crumb:has(.seed)>a:nth-child(2),.crumb .sl,.crumb .seed,.top .badge{display:none}
 th,td{padding:8px 10px}.top{padding:0 12px}
 .top nav{overflow-x:auto}.wrap{padding:28px 16px 48px}h1{font-size:26px}h1.mono{font-size:22px}}
"""
