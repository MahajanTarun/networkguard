"""Downloads against a local HTTPS server, and the private-address guard."""

import gzip
import http.server
import ssl
import subprocess
import threading

import pytest

from networkguard.compiler import fetch
from networkguard.compiler.fetch import (
    Fetcher,
    FetchError,
    RefusedError,
    is_public,
    trusted_context,
)

LIST = b"||example.com^\n" * 5000


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, body=b"", length=None, **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body) if length is None else length))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.hits.append(self.path)
        packed = gzip.compress(LIST)
        match self.path:
            case "/list":
                if self.headers.get("If-None-Match") == '"v1"':
                    return self.answer(304)
                self.answer(200, packed, Content_Encoding="gzip", ETag='"v1"')
            case "/plain":
                self.answer(200, LIST)
            case "/moved":
                self.answer(302, Location="/list")
            case "/loop":
                self.answer(302, Location="/loop")
            case "/to-http":
                self.answer(302, Location="http://example.com/")
            case "/to-private":
                self.answer(302, Location="https://192.168.1.1/admin")
            case "/half":
                self.answer(200, LIST[:100], length=len(LIST))
            case "/half-gzip":
                self.answer(200, packed[:-20], Content_Encoding="gzip")
            case "/bomb":
                self.answer(200, gzip.compress(bytes(50_000_000)), Content_Encoding="gzip")
            case "/flaky" if self.server.hits.count("/flaky") == 1:
                self.answer(503)
            case "/flaky":
                self.answer(200, LIST)
            case _:
                self.answer(404)


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tls")
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
        + ["-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"]
        + ["-keyout", folder / "key.pem", "-out", folder / "cert.pem"],
        check=True,
        capture_output=True,
    )
    return folder


@pytest.fixture
def server(certificate):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.hits = []
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate / "cert.pem", certificate / "key.pem")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.url = f"https://localhost:{server.server_port}"
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def fetcher(certificate):
    return Fetcher(
        max_bytes=1_000_000,
        timeout=5,
        retry_delay=0,
        allowed=lambda address: address in ("127.0.0.1", "::1"),
        context=ssl.create_default_context(cafile=certificate / "cert.pem"),
    )


def test_download_and_not_modified(server, fetcher):
    reply = fetcher.get(server.url + "/list")
    assert (reply.body, reply.etag) == (LIST, '"v1"')
    assert fetcher.get(server.url + "/list", reply.etag).body is None
    assert fetcher.get(server.url + "/plain").body == LIST
    assert fetcher.get(server.url + "/moved").body == LIST


@pytest.mark.parametrize("path", ["/half", "/half-gzip", "/missing"])
def test_failures_are_retried_then_reported(server, fetcher, path):
    with pytest.raises(FetchError):
        fetcher.get(server.url + path)
    assert len(server.hits) == fetcher.attempts


def test_temporary_failure(server, fetcher):
    assert fetcher.get(server.url + "/flaky").body == LIST


@pytest.mark.parametrize("path", ["/loop", "/to-http", "/to-private", "/bomb"])
def test_refused_without_retry(server, fetcher, path):
    with pytest.raises(RefusedError):
        fetcher.get(server.url + path)
    assert server.hits.count(path) == (6 if path == "/loop" else 1)


def test_untrusted_certificate(server, fetcher):
    fetcher.context = ssl.create_default_context()
    with pytest.raises(FetchError, match="(?i)certificate"):
        fetcher.get(server.url + "/list")
    assert server.hits == []


@pytest.fixture
def bare_python(monkeypatch, certificate):
    """A Python without certificates, on a system that has one."""
    paths = ssl.get_default_verify_paths()._replace(cafile=None, capath=None)
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: paths)
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(
        fetch, "_SYSTEM_CERTIFICATES", ("/does/not/exist", str(certificate / "cert.pem"))
    )


def test_system_certificates_are_used_when_python_has_none(server, fetcher, bare_python):
    fetcher.context = trusted_context()
    assert fetcher.context.verify_mode == ssl.CERT_REQUIRED and fetcher.context.check_hostname
    assert fetcher.get(server.url + "/list").body == LIST


def test_an_explicit_certificate_setting_is_respected(server, fetcher, bare_python, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/chosen/but/missing.pem")
    fetcher.context = trusted_context()
    with pytest.raises(FetchError, match="(?i)certificate"):
        fetcher.get(server.url + "/list")


def test_default_settings_refuse_local_servers(server):
    with pytest.raises(RefusedError, match="private"):
        Fetcher().get(server.url + "/list")
    assert server.hits == []


@pytest.mark.parametrize(
    "url", ["http://example.com/", "https://user:pw@example.com/", "https://", "https://a:x/"]
)
def test_bad_addresses(url):
    with pytest.raises(RefusedError):
        Fetcher().get(url)


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("1.1.1.1", True),
        ("2606:4700:4700::1111", True),
        ("64:ff9b::101:101", True),
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("192.168.1.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fd00::1", False),
        ("fe80::1", False),
        ("::ffff:192.168.1.1", False),
        ("64:ff9b::c0a8:101", False),
    ],
)
def test_public_addresses(address, expected):
    assert is_public(address) is expected
