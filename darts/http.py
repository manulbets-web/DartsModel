"""Polite HTTP helper for the scrapers (runs on GitHub Actions runners).

One request at a time with a fixed delay. A Cloudflare challenge, 403 or 429
is treated as "this source is not available" and raised, never retried around.
"""
import time

import requests

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 DartsModel-research (github.com/manulbets-web/DartsModel)")


class Blocked(RuntimeError):
    pass


class Http:
    def __init__(self, delay: float = 1.5):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
        self.delay = delay
        self._last = 0.0

    def get(self, url: str, **kw) -> requests.Response:
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        r = self.s.get(url, timeout=40, **kw)
        self._last = time.time()
        if r.status_code in (403, 429) or "cf-chl" in r.text[:5000]:
            raise Blocked(f"{r.status_code} at {url}")
        return r
