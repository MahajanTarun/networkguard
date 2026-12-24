"""Prepares a bundle for a small Linux device without Docker: see docs/SMALL-DEVICE.md.

AdGuard Home is set up here, in a throwaway container, and its finished configuration goes into
the bundle. So the device never shows an unprotected setup page. It uses one compact list for
everyone: gambling and bypass lists are left out, and basic also blocks listed adult sites.
"""

import argparse
import hashlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from ..compiler import config as configuration
from ..compiler.fetch import Fetcher, trusted_context
from ..compiler.run import run as compile_lists
from ..compiler.store import Store, StoreError
from . import settings as home
from .__main__ import IMAGE, HomeError, docker, need_docker, password
from .adguard import HOME_NETWORKS, AdGuard, AdGuardError

RELEASE = "https://github.com/AdguardTeam/AdGuardHome/releases/download/v1.0.3/"
BUILDS = {
    "armv7": "08616f8bc62a696c9b7fc0514a217fbdfcf6114c194f7e6ce2e009c2367e37b7",
}
LIST = "adguard-compact"
INSIDE = "/opt/adguardhome/work"
ON_DEVICE = "/var/lib/networkguard"
SCRIPTS = Path(__file__).parents[3] / "deploy" / "small-device"


def program(arch: str, data: Path) -> Path:
    archive = data / f"AdGuardHome_linux_{arch}.tar.gz"
    if not archive.exists():
        print("Downloading AdGuard Home...")
        with urllib.request.urlopen(
            RELEASE + archive.name, timeout=120, context=trusted_context()
        ) as reply:
            archive.write_bytes(reply.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != BUILDS[arch]:
        archive.unlink()
        raise HomeError(f"{archive.name} is damaged or was changed; not using it")
    return archive


def configuration_file(settings: home.Settings, secret: str, blocklist: Path) -> str:
    name = "networkguard-prepare"
    docker("rm", "--force", "--volumes", name, check=False)
    docker("run", "--detach", "--name", name, "--publish", "127.0.0.1::3000", IMAGE)
    try:
        port = int(docker("port", name, "3000/tcp").splitlines()[0].rpartition(":")[2])
        adguard = AdGuard(port, secret)
        adguard.wait("install/get_addresses")
        adguard.first_setup(secret)
        docker("exec", name, "mkdir", "-p", f"{INSIDE}/userfilters")
        docker("cp", str(blocklist), f"{name}:{INSIDE}/userfilters/ng-compact.txt")
        adguard.apply(settings, {"ng:compact": f"{INSIDE}/userfilters/ng-compact.txt"})
        # Never answer the internet, even if the router forwards port 53 by mistake.
        adguard.call(
            "access/set",
            {"allowed_clients": HOME_NETWORKS, "disallowed_clients": [], "blocked_hosts": []},
        )
        week = 7 * 24 * 60 * 60 * 1000
        adguard.call(
            "querylog/config/update",
            {"enabled": True, "interval": week, "anonymize_client_ip": False, "ignored": []},
            method="PUT",
        )
        docker("stop", name)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "AdGuardHome.yaml"
            docker("cp", f"{name}:/opt/adguardhome/conf/AdGuardHome.yaml", str(file))
            text = file.read_text(encoding="utf-8")
    finally:
        docker("rm", "--force", "--volumes", name, check=False)
    return text.replace(INSIDE, ON_DEVICE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=sorted(BUILDS), default="armv7")
    parser.add_argument("--settings", type=Path, default=Path("policy/home.toml"))
    parser.add_argument("--sources", type=Path, default=Path("policy/sources.toml"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args(argv)
    data = args.data / "device"
    bundle = data / "bundle"
    try:
        settings = home.load(args.settings)
        need_docker()
        data.mkdir(parents=True, exist_ok=True)
        archive = program(args.arch, data)
        store = Store(args.data)
        print("Downloading and checking the blocklist...")
        compile_lists(configuration.load(args.sources), store, Fetcher(), [LIST])
        content = store.active(LIST)
        if content is None:
            raise HomeError("there is no usable list yet, check your internet connection")
        shutil.rmtree(bundle, ignore_errors=True)
        bundle.mkdir(mode=0o700)
        (bundle / "compact.txt").write_bytes(content)
        print("Preparing the configuration...")
        text = configuration_file(settings, password(data), bundle / "compact.txt")
        (bundle / "AdGuardHome.yaml").write_text(text, encoding="utf-8")
        with tarfile.open(archive) as tar:
            member = tar.extractfile("./AdGuardHome/AdGuardHome")
            (bundle / "AdGuardHome").write_bytes(member.read())
        for script in SCRIPTS.iterdir():
            shutil.copyfile(script, bundle / script.name)
    except (
        HomeError, home.SettingsError, AdGuardError, StoreError, configuration.ConfigError, OSError,
    ) as error:  # fmt: skip
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Ready: {bundle}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
