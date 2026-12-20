import pytest

from app.services import scraper
from app.services.scraper import ScrapedArticle, ScrapeError
from app.services.url_safety import UnsafeURL, assert_public_http_url
from tests.conftest import ARTICLE

BODY = (ARTICLE + " ") * 3


def fake_fetch(url):
    return ScrapedArticle(url=url, title="Council approves budget", author="A. Reporter",
                          publish_date="2026-10-01", text=BODY)  # fmt: skip


def test_url_analysis_returns_scraped_meta_and_domain(monkeypatch, analyze):
    monkeypatch.setattr(scraper, "fetch_article", fake_fetch)
    job = analyze("url", "https://www.example.com/news/story")
    assert job["status"] == "done"
    res = job["result"]
    assert res["scraped"]["title"] == "Council approves budget"
    assert res["scraped"]["author"] == "A. Reporter"
    assert res["domain"]["domain"] == "example.com"  # www. is dropped
    assert res["indicators"]["clickbait"] is False


def test_scrape_failure_asks_for_pasted_text(monkeypatch, analyze):
    def boom(url):
        raise ScrapeError("The page took too long to load.")

    monkeypatch.setattr(scraper, "fetch_article", boom)
    job = analyze("url", "https://slow.example.com/story")
    assert job["status"] == "failed"
    assert "Paste the article text" in job["error"]


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/x", "http://127.0.0.1/admin", "http://localhost:8000/",
    "http://10.0.0.5/", "http://192.168.1.10/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/",
    "http://0.0.0.0/",
])  # fmt: skip
def test_ssrf_blocked(url):
    with pytest.raises(UnsafeURL):
        assert_public_http_url(url)


def test_hostname_resolving_to_private_ip_is_blocked(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 80))])
    with pytest.raises(UnsafeURL):
        assert_public_http_url("http://innocent-looking.example.com/")


def test_public_ip_is_allowed(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))])
    assert assert_public_http_url("https://example.com/story") == "example.com"


def test_redirect_to_private_address_is_blocked(monkeypatch):
    """A public page that redirects to an internal address must not be followed."""
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})

    real_client = httpx.Client
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))])
    monkeypatch.setattr(scraper.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(scraper, "_robots_allows", lambda *a, **k: True)
    with pytest.raises(ScrapeError):
        scraper.fetch_article("https://news.example.com/a")


def test_fallback_extractor_reads_article_html():
    html = f"""<html><head><title>Ignored</title><meta property="og:title" content="Budget approved">
    <meta name="author" content="Jo Writer"><meta property="article:published_time" content="2026-10-02"></head>
    <body><nav>menu</nav><article><p>{BODY}</p><p>Short.</p></article></body></html>"""
    title, author, date, text = scraper._extract_fallback(html)
    assert title == "Budget approved" and author == "Jo Writer" and date == "2026-10-02"
    assert "city council" in text and "Short." not in text
