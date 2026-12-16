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


BOT_UA = "DartsModelBot/0.1 (https://github.com/manulbets-web/DartsModel; research) python-requests"


class Http:
    def __init__(self, delay: float = 1.5, ua: str = UA, max_429: int = 4):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": ua, "Accept-Language": "en-GB,en;q=0.9"})
        self.delay = delay
        self.max_429 = max_429
        self._last = 0.0

    def get(self, url: str, **kw) -> requests.Response:
        for attempt in range(self.max_429 + 1):
            wait = self.delay - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            r = self.s.get(url, timeout=40, **kw)
            self._last = time.time()
            if r.status_code == 429 and attempt < self.max_429:
                # the server asked us to slow down: honour Retry-After
                time.sleep(min(float(r.headers.get("Retry-After", 30) or 30), 120))
                continue
            break
        if r.status_code in (403, 429) or "cf-chl" in r.text[:5000]:
            raise Blocked(f"{r.status_code} at {url}")
        return r
