"""Command line: networkguard-compile build | status | activate"""

import argparse
import sys
from pathlib import Path

from . import config as configuration
from .fetch import Fetcher
from .run import run
from .store import Store, StoreError


def _build(args: argparse.Namespace, config: configuration.Config, store: Store) -> int:
    if unknown := set(args.target or ()) - config.targets.keys():
        raise configuration.ConfigError(f"unknown target: {', '.join(sorted(unknown))}")
    sources, targets = run(config, store, Fetcher(), args.target or config.targets)
    for name, source in sources.items():
        count = len(source.parsed.domains) if source.parsed else 0
        print(f"source {name:20} {source.status:10} {count:>9,}  {source.error or ''}".rstrip())
    for name, result in targets.items():
        print(
            f"list   {name:20} {result.status:10} {result.domains:>9,}"
            f"  {result.bytes / 1e6:5.1f} MB  {(result.sha256 or '')[:12]}".rstrip()
        )
        for text in result.reasons:
            print(f"         {result.status}: {text}")
        for text in result.warnings:
            print(f"         note: {text}")
    if any(result.status in ("held", "rejected") for result in targets.values()):
        return 1  # the previous versions stay in use
    return 0


def _status(args: argparse.Namespace, config: configuration.Config, store: Store) -> int:
    for name in config.targets:
        state = store.state(name)
        print(name + (" (pinned to an older version)" if state["pinned"] else ""))
        for version in state["versions"]:
            mark = "active" if version["sha256"] == state["active"] else ""
            if version["held"]:
                mark = f"held: {version['held']}"
            count = version["report"]["domains"]
            print(f"  {version['sha256'][:12]}  {version['created']}  {count:>9,}  {mark}".rstrip())
    return 0


def _activate(args: argparse.Namespace, config: configuration.Config, store: Store) -> int:
    if args.name not in config.targets:
        raise configuration.ConfigError(f"unknown target: {args.name}")
    with store.locked():
        print(f"{args.name}: now using {store.activate(args.name, args.version)[:12]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="networkguard-compile", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("policy/sources.toml"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(required=True)
    build = commands.add_parser("build", help="download, compile and publish")
    build.add_argument("--target", action="append", help="only this list; may be repeated")
    build.set_defaults(run=_build)
    commands.add_parser("status", help="show stored versions").set_defaults(run=_status)
    activate = commands.add_parser("activate", help="approve a held version, or roll back")
    activate.add_argument("name")
    activate.add_argument("version", help="start of the version's checksum")
    activate.set_defaults(run=_activate)

    args = parser.parse_args(argv)
    try:
        return args.run(args, configuration.load(args.config), Store(args.data))
    except (configuration.ConfigError, StoreError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
