import httpx
import pytest

from crosscheck.quotes import quote_in
from crosscheck.reader import PageError, Reader
from crosscheck.safety import Blocked, check_url, is_public, resolve_public

HTML = "<html><title>T</title><body><nav>menu</nav><p>" + "Real content here. " * 20 + "</p></body></html>"


def reader(settings, handler):
    return Reader(settings.reader, httpx.AsyncClient(transport=httpx.MockTransport(handler)))


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "0.0.0.0", "::1",
                                "fd00::1", "::ffff:127.0.0.1", "100.64.0.1", "224.0.0.1"])
def test_private_addresses_are_not_public(ip):
    assert not is_public(ip)


def test_public_address():
    assert is_public("93.184.216.34")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/", "http://[::1]/", "ftp://x.org/",
                                 "http://user:pw@example.com/", "http://example.com:8080/"])
def test_bad_urls_are_refused(url):
    with pytest.raises(Blocked):
        check_url(url)


async def test_names_resolving_to_private_addresses_are_refused():
    with pytest.raises(Blocked):
        await resolve_public("localhost", 80)


async def test_redirect_to_a_private_address_is_blocked(settings):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    with pytest.raises(PageError, match="blocked"):
        await reader(settings, handler).read("https://site.test/a")


async def test_robots_txt_is_respected(settings):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})

    r = reader(settings, handler)
    assert (await r.read("https://site.test/public")).title == "T"
    with pytest.raises(PageError, match="robots"):
        await r.read("https://site.test/private/x")


async def test_size_limit_timeouts_and_types(settings):
    settings.reader.max_bytes = 1000
    settings.reader.max_chars = 500

    def handler(request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/slow":
            raise httpx.ReadTimeout("slow", request=request)
        if path == "/pdf":
            return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
        return httpx.Response(200, text="word " * 100_000, headers={"content-type": "text/plain"})

    r = reader(settings, handler)
    assert len((await r.read("https://site.test/big")).text) <= 500
    with pytest.raises(PageError, match="timed out"):
        await r.read("https://site.test/slow")
    with pytest.raises(PageError, match="content type"):
        await r.read("https://site.test/pdf")


async def test_pages_are_cached_and_navigation_is_stripped(settings):
    hits = []

    def handler(request):
        hits.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})

    r = reader(settings, handler)
    page = await r.read("https://site.test/a")
    await r.read("https://site.test/a")
    assert hits == ["/robots.txt", "/a"] and "menu" not in page.text


def test_quote_matching():
    page = "He said: “the bridge  opened in 1932” and left."
    assert quote_in('"the bridge opened in 1932"', page)
    assert not quote_in("the bridge opened in 1933 to great fanfare", page)
    assert not quote_in("the", page)
