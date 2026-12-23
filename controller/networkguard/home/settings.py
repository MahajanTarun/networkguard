"""Reads home.toml."""

import ipaddress
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..compiler.domains import normalise

PROFILES = {
    # profile: AdGuard Home tags that switch on the optional lists (see policy/sources.toml)
    "off": (),
    "basic": (),
    "family": ("user_child",),
    "strict": ("user_admin", "user_child", "user_regular"),
}


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Device:
    name: str
    ip: str
    profile: str


@dataclass(frozen=True)
class Settings:
    listen: str
    port: int
    dashboard_port: int
    profile: str
    allow: tuple[str, ...]
    block: tuple[str, ...]
    devices: tuple[Device, ...]


def _address(where: str, value: Any) -> str:
    try:
        address = ipaddress.ip_address(value if isinstance(value, str) else "")
    except ValueError:
        raise SettingsError(f"{where}: {value!r} is not an IP address") from None
    # A DNS server open to the internet is quickly abused, so only accept home addresses.
    if not address.is_private or address.is_unspecified:
        raise SettingsError(f"{where}: {value} is not a home network address")
    return str(address)


def _profile(where: str, value: Any) -> str:
    if value not in PROFILES:
        raise SettingsError(f"{where}: profile must be one of {', '.join(PROFILES)}")
    return value


def _port(where: str, value: Any) -> int:
    if type(value) is not int or not 1 <= value <= 65535:
        raise SettingsError(f"{where}: must be a port number")
    return value


def _domains(where: str, values: Any) -> tuple[str, ...]:
    if not isinstance(values, list):
        raise SettingsError(f"{where}: expected a list")
    result = []
    for value in values:
        domain = normalise(value) if isinstance(value, str) else None
        if not domain:
            raise SettingsError(f"{where}: {value!r} is not a site name like example.com")
        result.append(domain)
    return tuple(result)


def load(path: Path) -> Settings:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SettingsError(f"{path}: {error}") from error
    needed = {"listen", "port", "dashboard_port", "profile"}
    if missing := needed - data.keys():
        raise SettingsError(f"missing {', '.join(sorted(missing))}")
    if unknown := data.keys() - needed - {"allow", "block", "devices"}:
        raise SettingsError(f"unknown setting: {', '.join(sorted(unknown))}")

    devices = []
    for name, table in data.get("devices", {}).items():
        where = f"devices.{name}"
        if not re.fullmatch(r"[A-Za-z0-9 _-]{1,40}", name):
            raise SettingsError(f"{where}: use letters, digits, spaces, - and _")
        if not isinstance(table, dict) or table.keys() != {"ip", "profile"}:
            raise SettingsError(f"{where}: needs exactly ip and profile")
        ip = _address(where, table["ip"])
        devices.append(Device(name, ip, _profile(where, table["profile"])))
    if len({device.ip for device in devices}) != len(devices):
        raise SettingsError("two devices have the same address")

    return Settings(
        listen=_address("listen", data["listen"]),
        port=_port("port", data["port"]),
        dashboard_port=_port("dashboard_port", data["dashboard_port"]),
        profile=_profile("profile", data["profile"]),
        allow=_domains("allow", data.get("allow", [])),
        block=_domains("block", data.get("block", [])),
        devices=tuple(devices),
    )
