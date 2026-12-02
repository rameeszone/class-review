"""Link downloader: URL handling, safety checks, and downloads from a local test server."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.adapters.media import link_downloader as ld
from app.adapters.media.link_downloader import LinkDownloader, LinkError, direct_url


def test_google_drive_share_links_become_direct_downloads():
    for url in ("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?usp=sharing",
                "https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp",
                "https://drive.google.com/uc?export=download&id=1AbCdEfGhIjKlMnOp"):
        assert direct_url(url) == ("https://drive.usercontent.google.com/download?id=1AbCdEfGhIjKlMnOp"
                                   "&export=download&confirm=t")
    assert direct_url("https://example.com/class.mp4") == "https://example.com/class.mp4"


def test_only_https_links(tmp_path):
    with pytest.raises(LinkError, match="https"):
        LinkDownloader(10).download("http://example.com/a.mp4", tmp_path)
    with pytest.raises(LinkError, match="https"):
        LinkDownloader(10).download("file:///etc/passwd", tmp_path)


def test_private_addresses_are_refused(tmp_path):
    for host in ("localhost", "127.0.0.1", "169.254.169.254", "10.0.0.5"):
        with pytest.raises(LinkError, match="private network"):
            LinkDownloader(10).download(f"https://{host}/a.mp4", tmp_path)


# ---------------------------------------------------------------- local server (private allowed in tests)


class _Handler(BaseHTTPRequestHandler):
    routes: dict = {}

    def do_GET(self):  # noqa: N802
        status, kind, body = self.routes[self.path]
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    # The downloader only accepts https; let the test server's plain-http URL through by rewriting it.
    real_check = ld._check_host
    monkeypatch.setattr(ld, "_check_host",
                        lambda url, allow: real_check(url.replace("http://", "https://"), allow))
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_download_writes_the_file(server, tmp_path):
    _Handler.routes = {"/v.mp4": (200, "video/mp4", b"\x00" * 5000)}
    path = LinkDownloader(10_000, allow_private=True).download(f"{server}/v.mp4", tmp_path)
    assert path.parent == tmp_path and path.stat().st_size == 5000


def test_web_pages_and_oversized_files_are_rejected(server, tmp_path):
    _Handler.routes = {"/page": (200, "text/html; charset=utf-8", b"<html>sign in</html>"),
                       "/big": (200, "video/mp4", b"\x00" * 5000),
                       "/gone": (404, "text/plain", b"no")}
    d = LinkDownloader(1000, allow_private=True)
    with pytest.raises(LinkError, match="web page"):
        d.download(f"{server}/page", tmp_path)
    with pytest.raises(LinkError, match="larger than"):
        d.download(f"{server}/big", tmp_path)
    with pytest.raises(LinkError, match="could not be downloaded") as err:
        d.download(f"{server}/gone", tmp_path)
    assert server not in str(err.value)  # the URL is never echoed
    assert list(tmp_path.iterdir()) == []  # partial files removed
