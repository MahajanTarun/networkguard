import hashlib

import pytest

from networkguard.home import device
from networkguard.home.__main__ import HomeError


def test_a_changed_download_is_refused_and_removed(tmp_path, monkeypatch):
    archive = tmp_path / "AdGuardHome_linux_armv7.tar.gz"
    archive.write_bytes(b"good")
    monkeypatch.setitem(device.BUILDS, "armv7", hashlib.sha256(b"good").hexdigest())
    assert device.program("armv7", tmp_path) == archive
    archive.write_bytes(b"changed")
    with pytest.raises(HomeError):
        device.program("armv7", tmp_path)
    assert not archive.exists()


def test_the_scripts_the_bundle_needs_exist():
    names = {path.name for path in device.SCRIPTS.iterdir()}
    assert {"install.sh", "start.sh", "networkguard.initd"} <= names
