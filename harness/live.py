"""Live browser the chat agent can drive: open, click, hover, scroll, back. Read-only by construction:
- every request goes through the GET/HEAD-only guard (page JS cannot POST),
- top-level navigation stays on the seed's eTLD+1 (other hosts need the cluster approval gate),
- no typing exists; inputs, selects, textareas, submit buttons and anything inside a <form> are not clickable,
- downloads and popups are refused.
Each step saves an unedited screenshot + sidecar JSON in output/<seed>/browse/ and logs requests to requests.log."""
import hashlib
import json
import queue
import threading
from urllib.parse import urljoin, urlparse

from . import vault
from .browser import VIEWPORT
from .net import ALLOWED, UA, Net, utcnow
from .parsers import etld1, redact

MAX_EL = 80
# Clickables, accordion / FAQ / tab headers included (many are plain divs wired by JS: matched by aria / data /
# class, and a class-only match must look clickable and be a short header, not a whole panel). The `max` slots go
# to the elements nearest the viewport, so after a scroll the lower part of a long page gets ids too.
ELEMENTS_JS = """(max) => {
  const strict = 'a[href],button,[role=button],[role=tab],[role=link],[onclick],summary,input,select,textarea,' +
                 '[aria-expanded],[aria-controls],[data-toggle],[data-bs-toggle]';
  const loose = '[class*=accordion],[class*=collaps],[class*=faq],[class*=toggle],[class*=tab-title],[class*=tabs-title]';
  document.querySelectorAll('[data-jr]').forEach(e => e.removeAttribute('data-jr'));
  const c = [];
  for (const e of document.querySelectorAll(strict + ',' + loose)) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (r.width < 4 || r.height < 4 || cs.visibility === 'hidden' || cs.display === 'none') continue;
    if (!e.matches(strict) && (cs.cursor !== 'pointer' || (e.innerText || '').length > 120 || e.querySelector(strict))) continue;
    const dist = r.bottom < 0 ? -r.bottom : r.top > innerHeight ? r.top - innerHeight : 0;
    c.push({e, r, dist, i: c.length});
  }
  const pick = c.sort((a, b) => a.dist - b.dist || a.i - b.i).slice(0, max).sort((a, b) => a.i - b.i);
  return pick.map(({e, r}, k) => {
    const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || '').toLowerCase();
    const field = ['input', 'select', 'textarea'].includes(tag) || type === 'submit' || !!e.closest('form');
    const text = (e.innerText || e.getAttribute('aria-label') || e.getAttribute('title') || e.getAttribute('alt') ||
                  e.getAttribute('placeholder') || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
    const ax = e.getAttribute('aria-expanded');
    const toggle = tag === 'summary' ? (e.parentElement && e.parentElement.open ? 'open' : 'closed')
                 : ax === 'true' ? 'open' : ax === 'false' ? 'closed' : e.matches(loose) && tag !== 'a' ? 'toggle' : null;
    e.setAttribute('data-jr', k + 1);
    return {id: k + 1, tag, text, href: e.getAttribute('href') || null, field, toggle,
            onscreen: r.bottom > 0 && r.top < innerHeight,
            box: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]};
  });
}"""
# 'expand': open every <details> and every collapsed aria-expanded section in one step. Never clicks a link that
# goes somewhere, a form control, or a nav / menu / search / login / language toggle.
EXPAND_JS = """(max) => {
  let n = 0;
  document.querySelectorAll('details:not([open])').forEach(d => { if (!d.closest('form')) { d.open = true; n++; } });
  const skip = /menu|nav|search|cart|login|masuk|daftar|lang|bahasa|account|akun/i;
  for (const e of document.querySelectorAll('[aria-expanded=false]')) {
    if (n >= max) break;
    const href = (e.getAttribute('href') || '#').trim();
    if (e.closest('form,nav,header') || (e.tagName === 'A' && !/^(#|javascript:)/i.test(href))) continue;
    if (skip.test([e.className, e.id, e.getAttribute('aria-label') || '', e.getAttribute('aria-controls') || ''].join(' '))) continue;
    e.click(); n++;
  }
  return n;
}"""
# Text near the viewport (a screen above, two below), not the top of the page: after a scroll or an
# open of /page/#anchor the model reads the section it is looking at. Hidden nodes have no box and drop out.
VIEW_TEXT_JS = """(max) => {
  const w = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  const r = document.createRange(), out = []; let n, len = 0;
  while ((n = w.nextNode()) && len < max) {
    const t = n.textContent.replace(/\\s+/g, ' ').trim();
    if (!t || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(n.parentElement && n.parentElement.tagName)) continue;
    r.selectNodeContents(n); const b = r.getBoundingClientRect();
    if (b.height && b.bottom > -innerHeight && b.top < innerHeight * 2) { out.push(t); len += t.length + 1; }
  }
  return out.join('\\n');
}"""


class Session:
    """One browser per seed on its own thread (Playwright's sync API is bound to the thread that started it)."""

    def __init__(self, seed: str):
        self.seed, self.root = seed, etld1(seed)
        self.q: queue.Queue = queue.Queue()
        self.step = 0
        self.cursor = None
        self.blocked: list[str] = []
        threading.Thread(target=self._loop, daemon=True).start()

    def call(self, op: str, arg=None, timeout=90) -> dict:
        box: queue.Queue = queue.Queue()
        self.q.put((op, arg, box))
        try:
            ok, val = box.get(timeout=timeout)
        except queue.Empty:
            return {"error": "browser step timed out"}
        return val if ok else {"error": val}

    def _loop(self):
        from playwright.sync_api import sync_playwright
        net = Net(vault.ddir(self.seed) / "requests.log")
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            ctx = b.new_context(user_agent=UA, viewport=VIEWPORT, ignore_https_errors=True, locale="id-ID",
                                timezone_id="Asia/Jakarta", accept_downloads=False)
            self.pg = ctx.new_page()
            ctx.on("page", lambda pg: (self.blocked.append(f"popup {pg.url}"), pg.close()))  # new tabs are refused
            self.pg.route("**/*", lambda route, req: self._guard(net, route, req))
            self.pg.on("response", lambda r: r.request.is_navigation_request() and net.log(r.request.method, r.url, r.status))
            while True:
                op, arg, box = self.q.get()
                if op == "close":
                    box.put((True, {"closed": True}))
                    break
                try:
                    box.put((True, self._do(op, arg)))
                except Exception as e:
                    box.put((False, f"{type(e).__name__}: {str(e)[:200]}"))
            b.close()

    def on_seed(self, url: str) -> bool:
        u = urlparse(url)
        return u.scheme in ("http", "https") and bool(u.hostname) and etld1(u.hostname) == self.root

    def _guard(self, net, route, req):
        if req.method not in ALLOWED:
            net.log(req.method, req.url, "blocked-by-harness")
            return route.abort()
        if req.is_navigation_request() and req.frame == self.pg.main_frame and not self.on_seed(req.url):
            self.blocked.append(f"off-seed navigation {req.url}")
            net.log(req.method, req.url, "blocked-off-seed")
            return route.abort()
        return route.continue_()

    def _el(self, i):
        loc = self.pg.locator(f'[data-jr="{int(i)}"]')
        if loc.count() != 1:
            raise ValueError(f"element {i} not on the page any more; observe again")
        return loc

    def _center(self, loc):
        bb = loc.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
        return bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2

    def _do(self, op: str, arg) -> dict:
        self.blocked = []
        pg = self.pg
        prev = pg.url
        if op == "open":
            url = urljoin(f"https://{self.seed}/", str(arg or "/"))
            if not self.on_seed(url):
                raise ValueError(f"{url} is not on {self.root}; other domains need cluster approval")
            pg.goto(url, wait_until="load", timeout=45000)
        elif op in ("click", "hover"):
            meta = pg.evaluate(ELEMENTS_JS, MAX_EL)  # refresh ids so they match the last observation
            el = next((m for m in meta if m["id"] == int(arg)), None)
            if el is None:
                raise ValueError(f"no element {arg}; observe again")
            if op == "click" and el["field"]:
                raise ValueError(f"element {arg} is a form control or inside a form: clicking it is not allowed (read-only)")
            loc = self._el(arg)
            loc.scroll_into_view_if_needed(timeout=5000)
            x, y = self._center(loc)
            pg.mouse.move(x, y, steps=12)
            self.cursor = [round(x), round(y)]
            if op == "click":
                pg.mouse.click(x, y)
                pg.wait_for_load_state("load", timeout=20000)
        elif op == "scroll":
            dy = max(-3000, min(3000, int(arg or 700)))
            pg.mouse.wheel(0, dy)
        elif op == "back":
            pg.go_back(wait_until="load", timeout=20000)
        elif op == "expand":
            arg = f"{pg.evaluate(EXPAND_JS, 30)} collapsed section(s) opened"
        elif op != "observe":
            raise ValueError(f"unknown browser op {op!r}")
        pg.wait_for_timeout(1200)
        if not self.on_seed(pg.url) and self.on_seed(prev):  # a blocked navigation leaves Chrome's error page: go back
            pg.goto(prev, wait_until="load", timeout=45000)
        return self._observe(op, arg)

    def _observe(self, op, arg) -> dict:
        pg = self.pg
        els = pg.evaluate(ELEMENTS_JS, MAX_EL)
        self.step += 1
        d = vault.ddir(self.seed) / "browse"
        d.mkdir(exist_ok=True)
        f = d / f"step{self.step:03d}.png"
        pg.screenshot(path=str(f))
        t = utcnow()
        meta = {"step": self.step, "op": op, "arg": arg, "url": pg.url, "title": pg.title(), "captured_at_utc": t,
                "viewport": VIEWPORT, "cursor": self.cursor, "user_agent": UA, "edited": False,
                "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "blocked": self.blocked}
        f.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        text = redact(pg.evaluate(VIEW_TEXT_JS, 3000))[:3000]
        return {**meta, "shot": f"browse/{f.name}", "text": text, "elements": els,
                "scroll_y": pg.evaluate("Math.round(scrollY)"), "page_h": pg.evaluate("document.body ? document.body.scrollHeight : 0")}


SESSIONS: dict[str, Session] = {}
_lock = threading.Lock()


def step(seed: str, op: str, arg=None) -> dict:
    with _lock:  # ponytail: one browser per seed kept until close; add idle shutdown if memory matters
        s = SESSIONS.get(seed) or SESSIONS.setdefault(seed, Session(seed))
    if op == "close":
        SESSIONS.pop(seed, None)
    return s.call(op, arg)


def for_model(r: dict) -> str:
    """Text the model reads: page facts plus numbered elements (it cannot see the image)."""
    if r.get("error"):
        return f"Browser error: {r['error']}"
    lines = [f"URL: {r['url']}", f"Title: {r['title']}", f"Scroll: {r['scroll_y']} of {r['page_h']}px",
             f"Cursor: {r['cursor']}"]
    if r["blocked"]:
        lines.append("Blocked by harness: " + "; ".join(r["blocked"]))
    if r["op"] == "expand":
        lines.append(f"Expand: {r['arg']}")
    lines.append("Elements nearest the view (id kind text -> href); [form] = not clickable; [closed] = a collapsed "
                 "accordion / FAQ / tab: click it to read it; ids are renumbered after each step:")
    for e in r["elements"]:
        tg = f" [{e['toggle']}]" if e.get("toggle") else ""
        lines.append(f"[{e['id']}] {e['tag']}{tg}{' [form]' if e['field'] else ''}{'' if e['onscreen'] else ' (offscreen)'} {e['text']!r}"
                     + (f" -> {e['href']}" if e["href"] else ""))
    lines.append("Text around the current scroll position:\n" + r["text"])
    return "\n".join(lines)
