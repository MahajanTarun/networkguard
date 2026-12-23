"""Run NetworkGuard at home: start | update | status | check | stop"""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ..compiler import config as configuration
from ..compiler.domains import normalise
from ..compiler.fetch import Fetcher
from ..compiler.run import run as compile_lists
from ..compiler.store import Store, StoreError
from . import settings as home
from .adguard import AdGuard, AdGuardError
from .dns import is_blocked, lookup

IMAGE = (
    "adguard/adguardhome:v1.0.3"
    "@sha256:3b4649c9b1488ba0f4aca57c9a054bf70af1d712d34accd061c7d6fb7e450eb5"
)
NAME = "networkguard-dns"
INSIDE = "/opt/adguardhome/work/userfilters"
CATEGORIES = ("baseline", "nsfw", "gambling", "bypass")


class HomeError(Exception):
    pass


def docker(*words: str, check: bool = True) -> str:
    done = subprocess.run(["docker", *words], capture_output=True, text=True)
    if check and done.returncode:
        raise HomeError(f"docker {words[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip() if not done.returncode else ""


def need_docker() -> None:
    if not shutil.which("docker"):
        raise HomeError("Docker is not installed")
    if not docker("info", "--format", "{{.ServerVersion}}", check=False):
        raise HomeError("Docker is not running, or you may not use it")


def password(data: Path) -> str:
    path = data / "home" / "password"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as file:
            file.write(secrets.token_urlsafe(15) + "\n")
    return path.read_text().strip()


def start_container(settings: home.Settings) -> None:
    listen = f"[{settings.listen}]" if ":" in settings.listen else settings.listen
    ports = [f"{listen}:{settings.port}:53/udp", f"{listen}:{settings.port}:53/tcp"]
    ports.append(f"127.0.0.1:{settings.dashboard_port}:3000/tcp")
    label = " ".join([IMAGE, *ports])
    current = docker(
        "container", "inspect", NAME, "--format", '{{index .Config.Labels "networkguard"}}',
        check=False,
    )  # fmt: skip
    if current == label:
        docker("start", NAME)
        return
    if current:
        docker("rm", "--force", NAME)  # settings changed; the data is in volumes and stays
    publish = [word for port in ports for word in ("--publish", port)]
    try:
        docker(
            "run", "--detach", "--name", NAME, "--restart", "unless-stopped",
            "--label", f"networkguard={label}", *publish,
            "--volume", "networkguard-work:/opt/adguardhome/work",
            "--volume", "networkguard-conf:/opt/adguardhome/conf", IMAGE,
        )  # fmt: skip
    except HomeError:
        docker("rm", "--force", NAME, check=False)
        raise


def update_lists(args: argparse.Namespace) -> Store:
    config = configuration.load(args.sources)
    store = Store(args.data)
    print("Downloading and checking blocklists...")
    results = compile_lists(config, store, Fetcher(), [f"adguard-{c}" for c in CATEGORIES])[1]
    for name, result in results.items():
        print(f"  {name:18} {result.domains:>9,} sites  {result.status}")
        for reason in result.reasons:
            print(f"    {reason}")
        if store.active(name) is None:
            raise HomeError(f"{name}: there is no usable list yet, check your internet connection")
    return store


def install_lists(store: Store) -> tuple[dict[str, str], list[str]]:
    """Copy lists into the container, named after their content. Also returns outdated files."""
    docker("exec", NAME, "mkdir", "-p", INSIDE)
    present = docker("exec", NAME, "ls", INSIDE).split()
    lists, keep = {}, set()
    for category in CATEGORIES:
        sha256 = store.state(f"adguard-{category}")["active"]
        file = f"ng-{category}-{sha256[:16]}.txt"
        if file not in present:
            source = store.path(f"adguard-{category}", sha256)
            # Copy, then rename, so a broken copy is never taken for a complete one.
            docker("cp", str(source), f"{NAME}:{INSIDE}/{file}.part")
            docker("exec", NAME, "mv", f"{INSIDE}/{file}.part", f"{INSIDE}/{file}")
        lists[f"ng:{category}"] = f"{INSIDE}/{file}"
        keep.add(file)
    return lists, [name for name in present if name.startswith("ng-") and name not in keep]


def probe_names(store: Store, settings: home.Settings) -> dict[str, str]:
    """One site from each list that the default profile must block."""
    wanted = {
        "off": (),
        "basic": ("baseline",),
        "family": ("baseline", "nsfw"),
        "strict": CATEGORIES,
    }[settings.profile]
    names = {}
    for category in wanted:
        lines = store.active(f"adguard-{category}").decode().splitlines()
        entries = (line[2:].partition("^")[0] for line in lines[len(lines) // 2 :])
        names[category] = next(
            name for name in entries
            if "." in name and not any(name == a or name.endswith("." + a) for a in settings.allow)
        )  # fmt: skip
    return names


def is_trial(settings: home.Settings) -> bool:
    return settings.listen.startswith("127.") or settings.port != 53


def ask(name: str, settings: home.Settings, timeout: float = 5.0) -> list[str] | None:
    """Devices use UDP. Some Docker setups on macOS pass on only TCP, which is enough to try out."""
    answer = lookup(name, settings.listen, settings.port, timeout)
    if answer is None and is_trial(settings):
        answer = lookup(name, settings.listen, settings.port, timeout, tcp=True)
    return answer


def verify(store: Store, settings: home.Settings) -> None:
    """Ask real questions: AdGuard Home reports lists seconds before it enforces them."""
    waiting = probe_names(store, settings)
    until = time.monotonic() + 45
    while waiting and time.monotonic() < until:
        for category, name in list(waiting.items()):
            if is_blocked(ask(name, settings, 2)):
                del waiting[category]
        time.sleep(0.3)
    if waiting and ask("example.com", settings) is None:
        raise HomeError("it runs, but DNS questions from this computer get no answer over UDP")
    if waiting:
        raise HomeError(f"these lists are not taking effect: {', '.join(waiting)}")
    if not ask("example.com", settings):
        raise HomeError("blocking works, but normal sites do not resolve; check the internet")


def start(args: argparse.Namespace) -> None:
    example = args.settings.with_name("home.example.toml")
    if not args.settings.exists() and example.exists():
        shutil.copyfile(example, args.settings)
        print(f"Created {args.settings}: your settings")
    settings = home.load(args.settings)
    need_docker()
    store = update_lists(args)
    print("Starting the DNS server...")
    start_container(settings)
    secret = password(args.data)
    adguard = AdGuard(settings.dashboard_port, secret)
    until = time.monotonic() + 30
    while not (new := adguard.is_new()):
        try:
            adguard.call("status")
            break
        except AdGuardError as error:
            if "refused" in str(error) and " 401 " in str(error):
                raise HomeError(f"the password in {args.data}/home/password is wrong") from error
            if time.monotonic() > until:
                raise
            time.sleep(0.5)
    if new:
        adguard.first_setup(secret)
    lists, outdated = install_lists(store)
    adguard.apply(settings, lists)
    print("Testing...")
    verify(store, settings)
    for file in outdated:
        docker("exec", NAME, "rm", "-f", f"{INSIDE}/{file}")

    print(f"\nWorking. Profile: {settings.profile}")
    print(f"Dashboard: http://127.0.0.1:{settings.dashboard_port}  (user: admin)")
    print(f"Password:  in {args.data}/home/password")
    if is_trial(settings):
        print("This is a trial: no device uses it yet. See docs/USER-GUIDE.md.")
    else:
        print(f"Now set your router's DNS to {settings.listen}. See docs/USER-GUIDE.md.")


def status(args: argparse.Namespace) -> None:
    settings = home.load(args.settings)
    need_docker()
    state = docker("container", "inspect", NAME, "--format", "{{.State.Status}}", check=False)
    if state != "running":
        print("Not running")
        return
    adguard = AdGuard(settings.dashboard_port, password(args.data))
    stats = adguard.call("stats")
    total, blocked = stats["num_dns_queries"], stats["num_blocked_filtering"]
    print(f"Running on {settings.listen}, port {settings.port}. Profile: {settings.profile}")
    if not adguard.call("status")["protection_enabled"]:
        print("Blocking is PAUSED")
    print(f"Last 24 hours: {total:,} lookups, {blocked:,} blocked")
    for item in adguard.call("filtering/status")["filters"] or []:
        print(f"  {item['name']:14} {item['rules_count']:>9,} sites")


def check(args: argparse.Namespace) -> None:
    settings = home.load(args.settings)
    name = normalise(args.site)
    if not name:
        raise HomeError(f"{args.site!r} is not a site name like example.com")
    addresses = ask(name, settings)
    if addresses is None:
        raise HomeError("no answer; is it running?")
    if not is_blocked(addresses):
        print(f"{name}: allowed" if addresses else f"{name}: does not exist or has no address")
        return
    adguard = AdGuard(settings.dashboard_port, password(args.data))
    found = adguard.call(f"filtering/check_host?name={name}&client=127.0.0.1")
    rules = [rule["text"] for rule in found.get("rules") or []]
    if found["reason"].startswith("Filtered"):
        why = f"by the rule {rules[0]}" if rules else f"({found['reason']})"
    else:
        why = "by Cloudflare's adult and malware filter"
    print(f"{name}: BLOCKED {why}")
    print(f'To allow it, add "{name}" to allow in {args.settings} and run start again.')


def stop(args: argparse.Namespace) -> None:
    need_docker()
    if docker("container", "inspect", NAME, check=False):
        docker("stop", NAME)
    print("Stopped. If your router or a device uses it for DNS, change that back now,")
    print("or those devices will have no internet.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="networkguard", description=__doc__)
    parser.add_argument("--settings", type=Path, default=Path("policy/home.toml"))
    parser.add_argument("--sources", type=Path, default=Path("policy/sources.toml"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(required=True)
    for name, function, text in (
        ("start", start, "start it, or apply changed settings"),
        ("update", start, "get the newest blocklists"),
        ("status", status, "show whether it runs, and totals"),
        ("check", check, "is this site blocked, and why?"),
        ("stop", stop, "stop it"),
    ):
        command = commands.add_parser(name, help=text)
        command.set_defaults(run=function)
        if name == "check":
            command.add_argument("site")
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (
        HomeError, home.SettingsError, AdGuardError, StoreError, configuration.ConfigError,
        json.JSONDecodeError,
    ) as error:  # fmt: skip
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
