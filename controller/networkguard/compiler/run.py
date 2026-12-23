"""One compiler run: download, merge, check, publish."""

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

from .build import MAX_CHANGE, change, emit, merge, problems, read_entries
from .config import Config, Source
from .fetch import Fetcher, FetchError
from .parse import ParsedList, parse
from .store import Store


@dataclass
class SourceResult:
    status: str  # "updated", "unchanged", "stale" (using the last good copy) or "missing"
    parsed: ParsedList | None = None
    error: str | None = None


@dataclass
class TargetResult:
    status: str  # "activated", "unchanged", "held" or "rejected"
    domains: int = 0
    bytes: int = 0
    sha256: str | None = None
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _parse(body: bytes) -> ParsedList:
    return parse(body.decode("utf-8", errors="replace").splitlines())


def load_source(source: Source, store: Store, fetcher: Fetcher) -> SourceResult:
    meta = store.source_meta(source.name, source.url)
    try:
        reply = fetcher.get(source.url, meta["etag"] if meta else None)
        if reply.body is None:
            return SourceResult("unchanged", _parse(store.read_source(source.name, meta["sha256"])))
        parsed = _parse(reply.body)
        # An error page can arrive with status 200. Do not let it replace a good copy.
        if not parsed.domains:
            raise FetchError("contains no domains")
        if parsed.skipped > len(parsed.domains):
            raise FetchError("mostly unreadable, so probably not a domain list")
        store.save_source(source.name, source.url, reply.body, reply.etag)
        return SourceResult("updated", parsed)
    except FetchError as error:
        if meta:
            old = _parse(store.read_source(source.name, meta["sha256"]))
            return SourceResult("stale", old, str(error))
        return SourceResult("missing", None, str(error))


def compile_target(
    name: str, config: Config, sources: dict[str, SourceResult], store: Store
) -> TargetResult:
    target = config.targets[name]
    used = {source: sources[source] for source in target.sources}
    if missing := [source for source, result in used.items() if result.parsed is None]:
        return TargetResult("rejected", reasons=[f"no copy of {', '.join(missing)}"])

    compiled = merge(target, (result.parsed.domains for result in used.values()))
    content = emit(target, compiled)
    result = TargetResult("activated", compiled.entries, len(content))
    result.warnings += [
        f"{source}: using the last good copy ({r.error})"
        for source, r in used.items()
        if r.status == "stale"
    ]
    if skipped := sum(r.parsed.skipped for r in used.values()):
        result.warnings.append(f"{skipped} lines skipped")
    if unapplied := sum(r.parsed.unapplied_exceptions for r in used.values()):
        result.warnings.append(f"{unapplied} exceptions below a blocked domain not applied")
    if compiled.dropped_long:
        result.warnings.append(f"{compiled.dropped_long} names too long for the ESP32 left out")

    if reasons := problems(target, compiled, config.protected):
        result.status, result.reasons = "rejected", reasons
        return result

    definition = [list(target.sources), list(target.endings), target.tag]
    previous = store.active(name)
    if previous == content:
        store.clear_held(name)
        result.status, result.sha256 = "unchanged", store.state(name)["active"]
        return result
    if previous is not None:
        share = change(read_entries(previous), read_entries(content))
        # A large change is expected after the sources were edited, so do not hold it for that.
        edited = store.definition(name) != definition
        if share > MAX_CHANGE and not edited:
            result.reasons.append(f"{share:.0%} of the list changed")
        if store.state(name)["pinned"]:
            result.reasons.append("an older version was chosen by hand")
        if result.reasons:
            result.status = "held"

    report: dict[str, Any] = asdict(result)
    del report["sha256"]
    report["definition"] = definition
    held = "; ".join(result.reasons) or None
    result.sha256 = store.save(name, content, report, held)
    return result


def run(
    config: Config, store: Store, fetcher: Fetcher, targets: Iterable[str]
) -> tuple[dict[str, SourceResult], dict[str, TargetResult]]:
    targets = list(targets)
    needed = sorted({source for name in targets for source in config.targets[name].sources})
    with store.locked():
        with ThreadPoolExecutor(max_workers=4) as pool:
            loaded = pool.map(lambda n: load_source(config.sources[n], store, fetcher), needed)
            sources = dict(zip(needed, loaded, strict=True))
        return sources, {name: compile_target(name, config, sources, store) for name in targets}
