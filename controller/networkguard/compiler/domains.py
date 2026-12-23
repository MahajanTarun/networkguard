"""Domain names: normalising, and "is this name covered by that set?"."""

import re
from collections.abc import Iterator, Set

import idna

# Underscores and edge hyphens are not valid host names but do occur in DNS and in blocklists.
# The last label must contain a letter, which also excludes IPv4 addresses.
_NAME = re.compile(r"(?:[a-z0-9_-]{1,63}\.)+(?=[a-z0-9-]*[a-z])[a-z0-9-]{2,63}")
_LOCAL = {"localhost.localdomain"}


def normalise(name: str) -> str | None:
    """Return the lower-case ASCII form, or None if this is not a usable domain name."""
    name = name.strip().lower().removesuffix(".")
    if not name.isascii():
        try:
            name = idna.encode(name, uts46=True).decode("ascii")
        except idna.IDNAError:
            return None
    if len(name) > 253 or not _NAME.fullmatch(name) or name in _LOCAL:
        return None
    return name


def parents(name: str) -> Iterator[str]:
    """Yield every parent that is itself a domain: a.b.example.com -> b.example.com, example.com."""
    while True:
        _, _, name = name.partition(".")
        if "." not in name:
            return
        yield name


def covered(name: str, names: Set[str]) -> bool:
    """True if the name or one of its parents is in the set."""
    return name in names or any(parent in names for parent in parents(name))


def without_covered(names: Set[str]) -> set[str]:
    """Drop every name that is already covered by a parent in the same set."""
    return {name for name in names if not any(parent in names for parent in parents(name))}
