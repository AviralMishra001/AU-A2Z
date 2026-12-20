import gzip
import time
import urllib.error
import urllib.request

from . import config


class Fetcher:
    """Polite fetching with urllib (the AU site refuses other HTTP clients): one request at a time, a delay between them, retries."""

    def __init__(self, delay=None):
        self.delay = config.DELAY if delay is None else delay
        self._last = 0.0
        self._pw = self._browser = None

    def _wait(self):
        gap = self.delay - (time.time() - self._last)
        if gap > 0:
            time.sleep(gap)
        self._last = time.time()

    def _request(self, url, etag=None):
        """(status, body bytes, response headers). status 0 means the request failed."""
        headers = {"User-Agent": config.UA, "Accept-Encoding": "gzip"}
        if etag:
            headers["If-None-Match"] = etag
        for attempt in range(3):
            self._wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                    body = r.read()
                    return r.status, (gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body), r.headers
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                    continue
                return e.code, b"", e.headers
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt == 2:
                    return 0, b"", None
                time.sleep(2**attempt)
        return 0, b"", None

    def get_bytes(self, url):
        status, body, _ = self._request(url)
        if status != 200:
            raise RuntimeError(f"HTTP {status} for {url}")
        return body

    def get(self, url, etag=None):
        """(status, html, etag). status 304 means unchanged, 0 means the request failed."""
        status, body, headers = self._request(url, etag)
        if status != 200:
            return status, "", etag
        charset = headers.get_content_charset() or "utf-8"
        return 200, body.decode(charset, "replace"), headers.get("ETag")

    def render(self, url):
        """HTML after JavaScript has run. Only used for thin pages; empty string if Playwright is not installed."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return ""
        if self._browser is None:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
        page = self._browser.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=45000)
            return page.content()
        except Exception:
            return ""
        finally:
            page.close()

    def close(self):
        if self._browser:
            self._browser.close()
            self._pw.stop()
