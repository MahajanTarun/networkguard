"""Loads and checks sources.toml. Unknown keys are errors, so a typo cannot weaken a policy."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .domains import normalise

# The firmware holds about 288,000 domains and cuts off the rest, so stay well below that.
ESP32_MAX_DOMAINS = 250_000
ADGUARD_TAGS = {"user_admin", "user_child", "user_regular"}
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_ENDING = re.compile(r"(?=.*[a-z])[a-z0-9-]{2,63}")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    license: str


@dataclass(frozen=True)
class Rule:
    action: str  # "allow" or "block"
    domain: str


@dataclass(frozen=True)
class Target:
    name: str
    format: str  # "adguard" or "esp32"
    sources: tuple[str, ...]
    tag: str | None = None
    endings: tuple[str, ...] = ()  # whole top-level domains, such as "xxx"
    rules: tuple[Rule, ...] = ()
    max_domains: int | None = None


@dataclass(frozen=True)
class Config:
    sources: dict[str, Source]
    targets: dict[str, Target]
    protected: tuple[str, ...]


def _keys(where: str, table: Any, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(table, dict):
        raise ConfigError(f"{where}: expected a table")
    if missing := required - table.keys():
        raise ConfigError(f"{where}: missing {', '.join(sorted(missing))}")
    if unknown := table.keys() - required - optional:
        raise ConfigError(f"{where}: unknown {', '.join(sorted(unknown))}")


def _domain(where: str, value: Any) -> str:
    domain = normalise(value) if isinstance(value, str) else None
    if domain is None:
        raise ConfigError(f"{where}: {value!r} is not a domain name")
    return domain


def _target(name: str, table: Any, sources: dict[str, Source]) -> Target:
    where = f"targets.{name}"
    _keys(where, table, {"format", "sources"}, {"tag", "endings", "rules", "max_domains"})
    if table["format"] not in ("adguard", "esp32"):
        raise ConfigError(f"{where}: format must be 'adguard' or 'esp32'")
    esp32 = table["format"] == "esp32"

    if not isinstance(table["sources"], list) or not table["sources"]:
        raise ConfigError(f"{where}: sources must be a non-empty array")
    for source in table["sources"]:
        if source not in sources:
            raise ConfigError(f"{where}: unknown source {source!r}")

    tag = table.get("tag")
    if tag is not None and (esp32 or tag not in ADGUARD_TAGS):
        raise ConfigError(f"{where}: tag must be one of {sorted(ADGUARD_TAGS)}, on adguard targets")

    endings = table.get("endings", [])
    if not isinstance(endings, list) or not all(
        isinstance(ending, str) and _ENDING.fullmatch(ending) for ending in endings
    ):
        raise ConfigError(f'{where}: endings must be an array of names like "xxx", without a dot')
    if endings and esp32:
        raise ConfigError(f"{where}: the ESP32 firmware cannot block whole endings")

    rules = []
    for rule in table.get("rules", []):
        _keys(f"{where}.rules", rule, {"action", "domain"})
        if rule["action"] not in ("allow", "block"):
            raise ConfigError(f"{where}.rules: action must be 'allow' or 'block'")
        rules.append(Rule(rule["action"], _domain(f"{where}.rules", rule["domain"])))
    if rules and not esp32:
        raise ConfigError(f"{where}: custom rules reach AdGuard Home per client, not through lists")

    limit = table.get("max_domains", ESP32_MAX_DOMAINS if esp32 else None)
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ConfigError(f"{where}: max_domains must be a positive number")
    if esp32 and limit > ESP32_MAX_DOMAINS:
        raise ConfigError(f"{where}: max_domains cannot exceed {ESP32_MAX_DOMAINS} on an ESP32")
    return Target(
        name=name,
        format=table["format"],
        sources=tuple(table["sources"]),
        tag=tag,
        endings=tuple(endings),
        rules=tuple(rules),
        max_domains=limit,
    )


def load(path: Path) -> Config:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError(f"{path}: {error}") from error
    _keys("config", data, {"sources", "targets", "protected"})

    for section in ("sources", "targets"):
        if not isinstance(data[section], dict):
            raise ConfigError(f"{section}: expected a table")
        for name in data[section]:
            if not _ID.fullmatch(name):  # names become folder names
                raise ConfigError(f"{section}.{name}: use lower-case letters, digits and hyphens")

    sources = {}
    for name, table in data["sources"].items():
        _keys(f"sources.{name}", table, {"url", "license"})
        if not str(table["url"]).startswith("https://"):
            raise ConfigError(f"sources.{name}: url must start with https://")
        sources[name] = Source(name, table["url"], table["license"])
    targets = {name: _target(name, table, sources) for name, table in data["targets"].items()}
    protected = tuple(_domain("protected", name) for name in data["protected"])
    return Config(sources, targets, protected)
