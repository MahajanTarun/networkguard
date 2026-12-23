"""Merges parsed lists into one target, checks it and writes it in the engine's format."""

from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass, field

from .config import Target
from .domains import covered, parents, without_covered

# ESP32_AdBlocker silently ignores longer names, with its default "Max length of domain name".
ESP32_MAX_NAME = 98
MAX_CHANGE = 0.30


def _ending(name: str) -> str:
    return name.rpartition(".")[2]


@dataclass
class Compiled:
    blocks: set[str]
    allows: set[str] = field(default_factory=set)  # exceptions below a domain that stays blocked
    endings: frozenset[str] = frozenset()
    dropped_long: int = 0

    @property
    def entries(self) -> int:
        return len(self.blocks) + len(self.allows) + len(self.endings)

    def is_blocked(self, name: str) -> bool:
        blocked = covered(name, self.blocks) or _ending(name) in self.endings
        return blocked and not covered(name, self.allows)


def merge(target: Target, lists: Iterable[Set[str]]) -> Compiled:
    blocks = set().union(*lists)
    blocks |= {rule.domain for rule in target.rules if rule.action == "block"}
    allows = {rule.domain for rule in target.rules if rule.action == "allow"}

    # Engines disagree about a block below an allow: the ESP32 blocks it, AdGuard Home does not.
    # Removing such blocks makes "allow wins" true everywhere.
    if allows:
        blocks = {name for name in blocks if not covered(name, allows)}

    dropped = 0
    if target.format == "esp32":
        # Before removing covered names: a long name must not hide entries it would have covered.
        short = {name for name in blocks if len(name) <= ESP32_MAX_NAME}
        dropped = len(blocks) - len(short)
        blocks = short

    endings = frozenset(target.endings)
    if endings:
        blocks = {name for name in blocks if _ending(name) not in endings}
    blocks = without_covered(blocks)
    allows = {name for name in without_covered(allows) if any(p in blocks for p in parents(name))}
    return Compiled(blocks, allows, endings, dropped)


def problems(target: Target, compiled: Compiled, protected: Sequence[str]) -> list[str]:
    """Reasons why this list must not be used."""
    found = []
    if not compiled.blocks:
        found.append("the list is empty")
    if target.max_domains and compiled.entries > target.max_domains:
        found.append(f"{compiled.entries} domains; the limit is {target.max_domains}")
    if hit := [name for name in protected if compiled.is_blocked(name)]:
        found.append(f"blocks protected domains: {', '.join(hit)}")
    if target.format == "esp32":
        if long := [name for name in compiled.allows if len(name) > ESP32_MAX_NAME]:
            found.append(f"allow rules too long for the ESP32: {', '.join(sorted(long))}")
    return found


def change(old: Set[str], new: Set[str]) -> float:
    """The larger of the added and removed shares, so swapped content counts as well as size."""
    if not old:
        return 0.0
    return max(len(new - old), len(old - new)) / len(old)


def emit(target: Target, compiled: Compiled) -> bytes:
    """Same content gives the same bytes: no dates, sorted names."""
    suffix = f"^$ctag={target.tag}" if target.tag else "^"
    lines = [f"! NetworkGuard {target.name}"]
    lines += [f"@@||{name}{suffix}" for name in sorted(compiled.allows)]
    lines += [f"||{name}{suffix}" for name in sorted(compiled.blocks | compiled.endings)]
    return ("\n".join(lines) + "\n").encode("ascii")


def read_entries(content: bytes) -> set[str]:
    """The entries of an emitted list, for comparing two versions."""
    return {line.partition("^")[0] for line in content.decode("ascii").splitlines()[1:]}
