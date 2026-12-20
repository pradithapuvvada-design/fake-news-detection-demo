"""
URL scraping (FR-003) with SSRF protection (FR-010).

* only http/https; every hostname (and every redirect target) must resolve to public IPs
* max 3 redirects, 4 s overall deadline, 10 MB body limit, HTML content types only
* robots.txt is respected; if robots.txt cannot be read the page is allowed
* newspaper3k is used when installed; otherwise a BeautifulSoup fallback extracts the article

Known limit: the hostname is validated and then fetched, so a hostile DNS server could in theory
change its answer between the two steps (DNS rebinding). Run the API in a network that cannot
reach internal services (see risk I-06 in the SRS).
"""
import logging
import time
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.services.url_safety import UnsafeURL, assert_public_http_url

log = logging.getLogger(__name__)
_robots_cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}


class ScrapeError(Exception):
    """User-presentable failure. The UI then asks the user to paste the text instead."""


@dataclass
class ScrapedArticle:
    url: str
    title: str | None
    author: str | None
    publish_date: str | None
    text: str


def _fetch(url: str, deadline: float, accept_html_only: bool = True) -> tuple[str, str]:
    """GET with manual redirect handling. Returns (final_url, body_text)."""
    s = get_settings()
    headers = {"User-Agent": s.scrape_user_agent, "Accept": "text/html,application/xhtml+xml"}
    current = url
    with httpx.Client(timeout=httpx.Timeout(s.scrape_timeout_seconds), follow_redirects=False) as client:
        for _ in range(s.scrape_max_redirects + 1):
            if time.monotonic() > deadline:
                raise ScrapeError("The page took too long to load.")
            assert_public_http_url(current)
            with client.stream("GET", current, headers=headers) as resp:
                if resp.is_redirect:
                    location = resp.headers.get("location")
                    if not location:
                        raise ScrapeError("The page redirected without a destination.")
                    current = urljoin(current, location)
                    continue
                if resp.status_code >= 400:
                    raise ScrapeError(f"The site returned an error ({resp.status_code}).")
                ctype = resp.headers.get("content-type", "")
                if accept_html_only and "html" not in ctype and "text" not in ctype:
                    raise ScrapeError("That link is not a web page.")
                body = bytearray()
                for chunk in resp.iter_bytes():
                    body.extend(chunk)
                    if len(body) > s.scrape_max_bytes:
                        raise ScrapeError("The page is too large to analyze.")
                    if time.monotonic() > deadline:
                        raise ScrapeError("The page took too long to load.")
                encoding = resp.encoding or "utf-8"
                return current, bytes(body).decode(encoding, errors="replace")
    raise ScrapeError("The page redirected too many times.")


def _robots_allows(url: str, deadline: float) -> bool:
    s = get_settings()
    if not s.respect_robots_txt:
        return True
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in _robots_cache:
        parser = urllib.robotparser.RobotFileParser()
        try:
            _, body = _fetch(f"{origin}/robots.txt", deadline, accept_html_only=False)
            parser.parse(body.splitlines())
            _robots_cache[origin] = parser
        except Exception:  # noqa: BLE001 - unreadable robots.txt means "no restrictions"
            _robots_cache[origin] = None
    parser = _robots_cache[origin]
    return True if parser is None else parser.can_fetch(s.scrape_user_agent, url)


def _meta(soup: BeautifulSoup, *names: str) -> str | None:
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def _extract_fallback(html: str) -> tuple[str | None, str | None, str | None, str]:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]):
        t.decompose()
    title = _meta(soup, "og:title", "twitter:title") or (soup.title.string.strip() if soup.title and soup.title.string else None)
    if not title and soup.h1:
        title = soup.h1.get_text(" ", strip=True)
    author = _meta(soup, "author", "article:author")
    date = _meta(soup, "article:published_time", "date", "pubdate")
    container = soup.find("article") or soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in container.find_all("p")]
    text = "\n".join(p for p in paragraphs if len(p) >= 40)
    return title, author, date, text


def _extract(url: str, html: str) -> tuple[str | None, str | None, str | None, str]:
    try:  # preferred extractor, per the SRS
        from newspaper import Article

        art = Article(url)
        art.set_html(html)
        art.parse()
        if art.text and len(art.text) >= 200:
            date = art.publish_date.isoformat() if art.publish_date else None
            return art.title or None, ", ".join(art.authors) or None, date, art.text
    except Exception as exc:  # noqa: BLE001 - newspaper missing or failed: use the fallback
        log.debug("newspaper3k unavailable or failed (%s); using fallback extractor", exc)
    return _extract_fallback(html)


def fetch_article(url: str) -> ScrapedArticle:
    s = get_settings()
    deadline = time.monotonic() + s.scrape_timeout_seconds
    try:
        assert_public_http_url(url)
        if not _robots_allows(url, deadline):
            raise ScrapeError("This site asks automated tools not to read its pages.")
        final_url, html = _fetch(url, deadline)
    except UnsafeURL as exc:
        raise ScrapeError(str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise ScrapeError("The page took too long to load.") from exc
    except httpx.HTTPError as exc:
        raise ScrapeError("The page could not be reached.") from exc

    title, author, date, text = _extract(final_url, html)
    if len(text.split()) < 40:
        raise ScrapeError("We could not find the article text on that page.")
    return ScrapedArticle(url=final_url, title=title, author=author, publish_date=date, text=text)
