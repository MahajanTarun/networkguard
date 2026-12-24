"""Applies settings to AdGuard Home through its web API.

Only clients and lists whose names start with "ng:" are managed, plus a marked section of the
custom rules. Anything added by hand in the dashboard is left alone.
"""

import base64
import json
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from .settings import PROFILES, Settings

PLAIN = "https://cloudflare-dns.com/dns-query"
SECURITY = "https://security.cloudflare-dns.com/dns-query"  # also refuses known malware
FAMILY = "https://family.cloudflare-dns.com/dns-query"  # also refuses known adult sites
HOME_NETWORKS = [
    "10.0.0.0/8",
    "127.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "fc00::/7",
    "fe80::/10",
]
_BEGIN = "! networkguard: from home.toml, do not edit below"
_END = "! networkguard: end"


class AdGuardError(Exception):
    pass


class AdGuard:
    def __init__(self, port: int, password: str):
        self._base = f"http://127.0.0.1:{port}/control/"
        login = base64.b64encode(f"admin:{password}".encode()).decode()
        self._headers = {"Authorization": f"Basic {login}", "Content-Type": "application/json"}

    def call(self, path: str, body: Any = None, method: str | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self._base + path, data, self._headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                text = reply.read().decode()
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace").strip()[:300]
            raise AdGuardError(f"AdGuard Home refused {path}: {error.code} {detail}") from error
        except OSError as error:
            raise AdGuardError(f"AdGuard Home does not answer: {error}") from error
        try:
            return json.loads(text)
        except ValueError:
            return text

    def wait(self, path: str, seconds: float = 30) -> None:
        until = time.monotonic() + seconds
        while True:
            try:
                self.call(path)
                return
            except AdGuardError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.5)

    def is_new(self) -> bool:
        try:
            self.call("install/get_addresses")
            return True
        except AdGuardError:
            return False

    def first_setup(self, password: str) -> None:
        self.call(
            "install/configure",
            {
                "web": {"ip": "0.0.0.0", "port": 3000},
                "dns": {"ip": "0.0.0.0", "port": 53},
                "username": "admin",
                "password": password,
            },
        )
        self.wait("status")
        # The public list that comes preinstalled overlaps with ours.
        for item in self.call("filtering/status")["filters"] or []:
            self.call("filtering/remove_url", {"url": item["url"], "whitelist": False})

    def apply(self, settings: Settings, lists: dict[str, str]) -> None:
        """lists: name -> path inside the container."""
        self.call(
            "dns_config",
            {
                "upstream_dns": [SECURITY],
                "bootstrap_dns": ["1.1.1.1", "9.9.9.9"],
                "fallback_dns": ["https://dns.quad9.net/dns-query"],
                "ratelimit": 0,  # the default is 20 a second for the whole home together
                "cache_size": 16 * 1024 * 1024,
            },
        )
        self._apply_clients(settings)
        self._apply_rules(settings)
        self._apply_lists(lists)
        self.call("protection", {"enabled": True, "duration": 0})

    def _apply_clients(self, settings: Settings) -> None:
        wanted = {"ng:home": client("ng:home", HOME_NETWORKS, settings.profile, settings.allow)}
        for device in settings.devices:
            name = f"ng:{device.name}"
            wanted[name] = client(name, [device.ip], device.profile, settings.allow)
        current = self.call("clients")["clients"] or []
        existing = {item["name"] for item in current if item["name"].startswith("ng:")}
        # Remove first: a renamed device keeps its address, and two clients cannot share one.
        for name in existing:
            self.call("clients/delete", {"name": name})
        for value in wanted.values():
            self.call("clients/add", value)

    def _apply_rules(self, settings: Settings) -> None:
        current = self.call("filtering/status").get("user_rules") or []
        self.call("filtering/set_rules", {"rules": merge_rules(current, settings)})

    def _apply_lists(self, lists: dict[str, str]) -> None:
        self.call("filtering/config", {"enabled": True, "interval": 24})
        found = self.call("filtering/status")["filters"] or []
        existing = {item["name"]: item for item in found if item["name"].startswith("ng:")}
        for name, item in existing.items():
            if lists.get(name) != item["url"]:
                self.call("filtering/remove_url", {"url": item["url"], "whitelist": False})
        for name, path in lists.items():
            if name not in existing or existing[name]["url"] != path:
                self.call("filtering/add_url", {"name": name, "url": path, "whitelist": False})


def client(name: str, ids: list[str], profile: str, allow: Sequence[str]) -> dict[str, Any]:
    family = "user_child" in PROFILES[profile]
    upstreams = []
    if family:
        # Cloudflare would refuse an allowed site too, so send those to its unfiltered service.
        upstreams = [FAMILY, *(f"[/{domain}/]{PLAIN}" for domain in allow)]
    elif profile == "off":
        upstreams = [PLAIN]
    engines = ("bing", "duckduckgo", "ecosia", "google", "pixabay", "yandex", "youtube")
    return {
        "name": name,
        "ids": ids,
        "tags": list(PROFILES[profile]),
        "upstreams": upstreams,
        "use_global_settings": False,
        "filtering_enabled": profile != "off",
        "parental_enabled": False,
        "safebrowsing_enabled": False,
        "safe_search": {"enabled": family, **dict.fromkeys(engines, family)},
        "use_global_blocked_services": True,
        "blocked_services": [],
        "ignore_querylog": False,
        "ignore_statistics": False,
    }


def merge_rules(current: Sequence[str], settings: Settings) -> list[str]:
    """Replace our marked section and keep every other rule."""
    kept, ours = [], False
    for rule in current:
        if rule == _BEGIN:
            ours = True
        elif rule == _END:
            ours = False
        elif not ours:
            kept.append(rule)
    blocks = [domain for domain in settings.block if domain not in settings.allow]
    rules = [f"@@||{domain}^" for domain in settings.allow] + [f"||{domain}^" for domain in blocks]
    return [*kept, _BEGIN, *rules, _END] if rules else kept
