"""Downloads lists over HTTPS, and only from public addresses."""

import http.client
import ipaddress
import os
import socket
import ssl
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit

_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_REDIRECTS = {301, 302, 303, 307, 308}
# The operating system's trusted certificates: macOS, then Debian and Ubuntu.
_SYSTEM_CERTIFICATES = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt")


class FetchError(Exception):
    pass


class RefusedError(FetchError):
    """Not allowed, so trying again is pointless."""


@dataclass(frozen=True)
class Response:
    body: bytes | None  # None: not modified
    etag: str | None


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in _NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not ip.is_multicast


def trusted_context() -> ssl.SSLContext:
    """Verify servers, using the system's certificates if this Python came without any.

    Python from python.org has none on macOS until its "Install Certificates" script is run.
    """
    paths = ssl.get_default_verify_paths()
    configured = paths.openssl_cafile_env in os.environ or paths.openssl_capath_env in os.environ
    if not (paths.cafile or paths.capath or configured):
        for path in _SYSTEM_CERTIFICATES:
            if Path(path).is_file():
                return ssl.create_default_context(cafile=path)
    return ssl.create_default_context()


class _PinnedConnection(http.client.HTTPSConnection):
    """Connects to the address that was checked, so a second DNS answer cannot redirect it."""

    def __init__(self, address: str, host: str, port: int, timeout: float, context: ssl.SSLContext):
        super().__init__(host, port, timeout=timeout, context=context)
        self._address = address
        self._tls = context

    def connect(self) -> None:
        raw = socket.create_connection((self._address, self.port), self.timeout)
        try:
            self.sock = self._tls.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


@dataclass
class Fetcher:
    max_bytes: int = 64 * 1024 * 1024
    timeout: float = 20.0  # for each network operation
    deadline: float = 120.0  # for one attempt, including redirects
    attempts: int = 3
    retry_delay: float = 2.0
    allowed: Callable[[str], bool] = is_public
    context: ssl.SSLContext = field(default_factory=trusted_context)

    def get(self, url: str, etag: str | None = None) -> Response:
        for attempt in range(1, self.attempts + 1):
            try:
                return self._get(url, etag, time.monotonic() + self.deadline)
            except RefusedError:
                raise
            except (FetchError, OSError, http.client.HTTPException, zlib.error) as error:
                if attempt == self.attempts:
                    raise FetchError(f"{error or type(error).__name__}") from error
                time.sleep(self.retry_delay * attempt)
        raise AssertionError("unreachable")

    def _get(self, url: str, etag: str | None, deadline: float) -> Response:
        for _ in range(6):
            connection, path = self._open(url)
            try:
                headers = {"User-Agent": "NetworkGuard", "Accept-Encoding": "gzip"}
                if etag:
                    headers["If-None-Match"] = etag
                connection.request("GET", path, headers=headers)
                reply = connection.getresponse()
                if reply.status in _REDIRECTS and (location := reply.getheader("Location")):
                    url = urljoin(url, location)
                    continue
                if reply.status == 304 and etag:
                    return Response(None, etag)
                if reply.status != 200:
                    raise FetchError(f"HTTP {reply.status}")
                return Response(self._read(reply, deadline), reply.getheader("ETag"))
            finally:
                connection.close()
        raise RefusedError("too many redirects")

    def _open(self, url: str) -> tuple[_PinnedConnection, str]:
        parts = urlsplit(url)
        try:
            port = parts.port or 443
        except ValueError as error:
            raise RefusedError(f"bad address {url}") from error
        if parts.scheme != "https" or not parts.hostname or parts.username is not None:
            raise RefusedError(f"not a plain https:// address: {url}")
        found = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
        addresses = [str(entry[4][0]).partition("%")[0] for entry in found]
        for address in addresses:
            if not self.allowed(address):
                raise RefusedError(f"{parts.hostname} points to a private address ({address})")
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        # Prefer IPv4: many home networks have IPv6 addresses without working IPv6 internet.
        address = min(addresses, key=lambda a: ":" in a)
        return _PinnedConnection(address, parts.hostname, port, self.timeout, self.context), path

    def _read(self, reply: http.client.HTTPResponse, deadline: float) -> bytes:
        encoding = (reply.getheader("Content-Encoding") or "identity").lower()
        if encoding not in ("identity", "gzip"):
            raise FetchError(f"unsupported encoding {encoding}")
        unzip = zlib.decompressobj(wbits=31) if encoding == "gzip" else None
        expected = reply.length
        received = 0
        body = bytearray()
        while chunk := reply.read(65536):
            received += len(chunk)
            # One byte over the limit is enough to know, however small the compressed data is.
            body += unzip.decompress(chunk, self.max_bytes + 1 - len(body)) if unzip else chunk
            if len(body) > self.max_bytes:
                raise RefusedError(f"larger than {self.max_bytes} bytes")
            if time.monotonic() > deadline:
                raise FetchError("download took too long")
        if (expected is not None and received != expected) or (unzip and not unzip.eof):
            raise FetchError("download is incomplete")
        return bytes(body)
