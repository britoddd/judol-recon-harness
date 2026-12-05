"""Playwright Chromium with the same GET/HEAD-only guard as net.py. Page JS cannot POST anywhere."""
from contextlib import contextmanager

from .net import ALLOWED, UA

VIEWPORT = {"width": 1440, "height": 900}


@contextmanager
def page(net):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, viewport=VIEWPORT, ignore_https_errors=True, locale="id-ID",
                            timezone_id="Asia/Jakarta")
        pg = ctx.new_page()

        def guard(route, req):
            if req.method not in ALLOWED:
                net.log(req.method, req.url, "blocked-by-harness")
                return route.abort()
            return route.continue_()

        pg.route("**/*", guard)
        pg.on("response", lambda r: r.request.is_navigation_request() and net.log(r.request.method, r.url, r.status))
        try:
            yield pg
        finally:
            b.close()
