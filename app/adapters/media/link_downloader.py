"""Download a recording from a link into the run folder (the brief: "upload or link").

Safety (this runs on a public page):
- https only; the host must resolve to public addresses (no private, loopback, link-local or reserved
  ranges, so the server's own network and the cloud metadata service cannot be reached); every redirect
  is checked again.
- A size limit is enforced while downloading; a web page (e.g. a sign-in page) is rejected.
- Google Drive "share" links are turned into direct-download links where possible.
- Error messages never contain the URL (it may identify a person or class).
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

_DRIVE_ID = re.compile(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:[^#]*&)?id=)([\w-]{10,})")
_CHUNK = 1024 * 1024


class LinkError(Exception):
    """The link cannot be used. The message is safe to show to the user."""


def direct_url(url: str) -> str:
    """Google Drive share links -> direct download (skipping Drive's virus-scan page); others unchanged."""
    match = _DRIVE_ID.search(url)
    if match:
        return f"https://drive.usercontent.google.com/download?id={match.group(1)}&export=download&confirm=t"
    return url


def _check_host(url: str, allow_private: bool) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise LinkError("Please give an https:// link.")
    if allow_private:
        return
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as err:
        raise LinkError("The link's web address could not be found.") from err
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise LinkError("That link points to a private network address and cannot be used.")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_private: bool) -> None:
        self._allow_private = allow_private

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_host(newurl, self._allow_private)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LinkDownloader:
    def __init__(self, max_bytes: int, timeout_seconds: float = 60.0, allow_private: bool = False) -> None:
        self._max = max_bytes
        self._timeout = timeout_seconds
        self._allow_private = allow_private  # tests only

    def download(self, url: str, dest_dir: Path) -> Path:
        url = direct_url(url.strip())
        _check_host(url, self._allow_private)
        opener = urllib.request.build_opener(_CheckedRedirects(self._allow_private))
        request = urllib.request.Request(url, headers={"User-Agent": "class-review/1.0"})
        target = dest_dir / "recording-from-link"
        try:
            with opener.open(request, timeout=self._timeout) as response:
                kind = (response.headers.get("Content-Type") or "").lower()
                if kind.startswith("text/html"):
                    raise LinkError("The link opened a web page, not a video. Use a direct download link, "
                                    "or share the file as 'Anyone with the link can view'.")
                declared = int(response.headers.get("Content-Length") or 0)
                if declared > self._max:
                    raise LinkError(f"The file is larger than {self._max // (1024 * 1024)} MB.")
                written = 0
                with target.open("wb") as out:
                    while chunk := response.read(_CHUNK):
                        written += len(chunk)
                        if written > self._max:
                            raise LinkError(f"The file is larger than {self._max // (1024 * 1024)} MB.")
                        out.write(chunk)
        except LinkError:
            target.unlink(missing_ok=True)
            raise
        except (OSError, ValueError) as err:  # URLError, HTTPError, timeouts, bad URLs
            target.unlink(missing_ok=True)
            raise LinkError("The recording could not be downloaded from that link.") from err
        if written == 0:
            raise LinkError("The link returned an empty file.")
        return target
