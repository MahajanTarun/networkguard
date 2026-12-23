import socket
import struct
import threading
from pathlib import Path

import pytest

from networkguard.home import settings as home
from networkguard.home.adguard import FAMILY, PLAIN, client, merge_rules
from networkguard.home.dns import is_blocked, lookup

ROOT = Path(__file__).parents[3]
GOOD = """
listen = "192.168.1.10"
port = 53
dashboard_port = 8053
profile = "family"
allow = ["Good.example"]
block = ["bad.example", "good.example"]
[devices.tv]
ip = "192.168.1.30"
profile = "basic"
"""


def load(tmp_path, text):
    path = tmp_path / "home.toml"
    path.write_text(text)
    return home.load(path)


def test_shipped_settings_are_a_harmless_trial():
    settings = home.load(ROOT / "policy/home.example.toml")
    assert (settings.listen, settings.port) == ("127.0.0.1", 5354)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("192.168.1.10", "8.8.8.8", "not a home network"),
        ("192.168.1.10", "0.0.0.0", "not a home network"),
        ("192.168.1.10", "server", "not an IP"),
        ("port = 53\n", "port = 0\n", "port number"),
        ('"family"', '"famly"', "profile must be"),
        ('"basic"', '"kids"', "devices.tv"),
        ("allow", "alow", "unknown setting"),
        ("bad.example", "https://bad.example/x", "not a site name"),
        ("[devices.tv]", '[devices."tv;rm"]', "letters"),
        ('profile = "basic"', "", "exactly ip and profile"),
        ("[devices.tv]", '[devices.b]\nip="192.168.1.30"\nprofile="off"\n[devices.tv]', "same"),
        ("listen", "[listen", "home.toml"),
    ],
)
def test_mistakes_are_explained(tmp_path, old, new, message):
    load(tmp_path, GOOD)
    with pytest.raises(home.SettingsError, match=message):
        load(tmp_path, GOOD.replace(old, new, 1))


def test_profiles_become_clients():
    family = client("a", [], "family", ["good.example"])
    assert family["tags"] == ["user_child"]
    assert family["safe_search"]["enabled"] and family["safe_search"]["youtube"]
    assert family["upstreams"] == [FAMILY, f"[/good.example/]{PLAIN}"]
    basic = client("b", [], "basic", [])
    assert (basic["tags"], basic["upstreams"]) == ([], [])
    assert basic["filtering_enabled"] and not basic["safe_search"]["enabled"]
    assert client("c", [], "off", [])["filtering_enabled"] is False
    assert len(client("d", [], "strict", [])["tags"]) == 3


def test_rules_added_in_the_dashboard_survive(tmp_path):
    settings = load(tmp_path, GOOD)
    once = merge_rules(["@@||mine.example^"], settings)
    assert once[0] == "@@||mine.example^"
    assert "@@||good.example^" in once and "||bad.example^" in once
    assert "||good.example^" not in once  # allow wins
    assert merge_rules(once, settings) == once
    nothing = GOOD.replace('["Good.example"]', "[]").replace(
        '["bad.example", "good.example"]', "[]"
    )
    assert merge_rules(once, load(tmp_path, nothing)) == ["@@||mine.example^"]


@pytest.mark.parametrize("tcp", [False, True])
def test_lookup(tcp):
    kind = socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM
    server = socket.socket(socket.AF_INET, kind)
    server.bind(("127.0.0.1", 0))

    def reply(query):
        alias = b"\xc0\x0c\0\5\0\1\0\0\0\1\0\4\1b\xc0\x0c"
        address = b"\xc0\x0c\0\1\0\1\0\0\0\1\0\4\0\0\0\0"
        return query[:2] + b"\x81\x80\0\1\0\2\0\0\0\0" + query[12:] + alias + address

    def serve():
        if tcp:
            server.listen()
            connection, _ = server.accept()
            answer = reply(connection.recv(500)[2:])
            for byte in struct.pack(">H", len(answer)) + answer:
                connection.send(bytes([byte]))
            connection.close()
        else:
            query, peer = server.recvfrom(500)
            server.sendto(reply(query), peer)

    threading.Thread(target=serve, daemon=True).start()
    answer = lookup("www.example.com", "127.0.0.1", server.getsockname()[1], 3, tcp)
    server.close()
    assert answer == ["0.0.0.0"] and is_blocked(answer)


def test_lookup_without_a_server():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as unused:
        unused.bind(("127.0.0.1", 0))
        assert lookup("example.com", "127.0.0.1", unused.getsockname()[1], 0.2) is None
    assert not is_blocked(None) and not is_blocked([])
