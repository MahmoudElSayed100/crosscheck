"""Fetch a web page and reduce it to plain text, with limits. Page text is data, never instructions."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from crosscheck.config import ReaderCfg
from crosscheck.safety import Blocked, GuardedBackend, check_url


class PageError(Exception):
    pass


@dataclass
class Page:
    url: str
    title: str
    text: str


def extract(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript", "template", "nav", "footer", "header", "aside", "form",
                     "svg", "iframe"]):
        tag.decompose()
    for sup in soup.find_all("sup"):
        if re.fullmatch(r"\s*(\[.*\]|)\s*", sup.get_text()):  # footnote markers
            sup.decompose()
        elif sup.get_text().strip().lstrip("-−").isdigit():  # exponents: keep 10^6 from reading as 10
            sup.insert_before("^")
            sup.unwrap()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    blocks = root.find_all(["p", "li", "h1", "h2", "h3", "td", "th", "blockquote", "pre"])
    lines = [b.get_text("", strip=False) for b in blocks] or [root.get_text(" ")]
    text = "\n".join(re.sub(r"\s+", " ", line).strip() for line in lines)
    return title, re.sub(r"\n{2,}", "\n", text).strip()


def default_client(cfg: ReaderCfg) -> httpx.AsyncClient:
    headers = {"User-Agent": cfg.user_agent, "Accept": "text/html,text/plain;q=0.9"}
    if os.environ.get("CROSSCHECK_USE_PROXY"):
        # A corporate or sandbox proxy does the DNS lookup, so only the URL checks apply.
        return httpx.AsyncClient(headers=headers, timeout=cfg.timeout_s, trust_env=True)
    transport = httpx.AsyncHTTPTransport()
    transport._pool._network_backend = GuardedBackend()  # httpx has no public hook for this
    return httpx.AsyncClient(headers=headers, timeout=cfg.timeout_s, transport=transport, trust_env=False)


class Reader:
    def __init__(self, cfg: ReaderCfg, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.client = client or default_client(cfg)
        self.cache: dict[str, Page] = {}
        self._robots: dict[str, RobotFileParser] = {}

    async def _get(self, url: str) -> tuple[str, str, str]:
        """GET with redirects followed by hand so every hop is checked. Returns (url, type, body)."""
        for _ in range(5):
            check_url(url)
            async with self.client.stream("GET", url, follow_redirects=False) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code >= 400:
                    raise PageError(f"HTTP {r.status_code}")
                ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype not in ("text/html", "text/plain", "application/xhtml+xml", ""):
                    raise PageError(f"unsupported content type {ctype}")
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > self.cfg.max_bytes:
                        del body[self.cfg.max_bytes :]
                        break
                return url, ctype, body.decode(r.encoding or "utf-8", errors="replace")
        raise PageError("too many redirects")

    async def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            robots = RobotFileParser()
            try:
                _, _, body = await self._get(origin + "/robots.txt")
                robots.parse(body.splitlines())
            except PageError as e:
                # 4xx means no rules; anything else means we cannot tell, so stay out
                robots.parse([] if str(e).startswith("HTTP 4") else ["User-agent: *", "Disallow: /"])
            self._robots[origin] = robots
        return self._robots[origin].can_fetch(self.cfg.user_agent, url)

    async def read(self, url: str) -> Page:
        if url in self.cache:
            return self.cache[url]
        try:
            check_url(url)
            if not await self._allowed(url):
                raise PageError("disallowed by robots.txt")
            final, ctype, body = await self._get(url)
            if final != url and not await self._allowed(final):
                raise PageError("disallowed by robots.txt")
        except Blocked as e:
            raise PageError(f"blocked: {e}") from e
        except httpx.TimeoutException as e:
            raise PageError("timed out") from e
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise PageError(f"network error: {type(e).__name__}") from e
        title, text = ("", body) if ctype == "text/plain" else extract(body)
        if len(text) < 200:
            raise PageError("no readable text")
        page = Page(url=final, title=title[:200] or final, text=text[: self.cfg.max_chars])
        self.cache[url] = page
        return page
