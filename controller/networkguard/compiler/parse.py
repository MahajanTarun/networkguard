"""Reads hosts, adblock, plain-domain and wildcard lists."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from .domains import covered, normalise

_SINKHOLES = {"0.0.0.0", "127.0.0.1", "::", "::1"}
# Only after a space: "example.com##.banner" hides part of a page and must not block the site.
_COMMENT = re.compile(r"\s#.*")


@dataclass
class ParsedList:
    domains: set[str] = field(default_factory=set)
    skipped: int = 0  # lines that DNS cannot apply, or that are not understood
    unapplied_exceptions: int = 0  # exceptions below a domain that stays blocked


def parse(lines: Iterable[str]) -> ParsedList:
    result = ParsedList()
    exceptions: set[str] = set()
    cancelled: set[str] = set()

    for raw in lines:
        line = raw.strip()
        if not line or line[0] in "!#[":
            continue

        target = result.domains
        if line.startswith(("||", "@@||")):
            if line[0] == "@":
                target = exceptions
                line = line[2:]
            name, separator, options = line[2:].partition("^")
            options = options.removeprefix("|")
            if options == "$badfilter" and target is result.domains:
                target = cancelled
            elif options not in ("", "$important"):
                separator = ""  # applies only to some requests, so it is not a plain domain block
            names = [name] if separator else []
        else:
            fields = _COMMENT.sub("", line).split()
            if len(fields) > 1 and fields[0] in _SINKHOLES:
                names = fields[1:]
            elif len(fields) == 1:
                names = [fields[0].removeprefix("*.")]
            else:
                names = []

        valid = [domain for name in names if (domain := normalise(name))]
        if not valid:
            result.skipped += 1
        target.update(valid)

    result.domains -= cancelled
    if exceptions:
        # Exceptions act only within their own list. Passing them on could unblock a domain that
        # another list blocks, for example an adult site excepted by an advertising list.
        result.domains = {name for name in result.domains if not covered(name, exceptions)}
        result.unapplied_exceptions = sum(covered(name, result.domains) for name in exceptions)
    return result
