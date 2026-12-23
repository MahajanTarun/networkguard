"""Whole runs with a fake download step: what is published, held, rejected or kept."""

import multiprocessing
from pathlib import Path

import pytest

from networkguard.compiler import config as configuration
from networkguard.compiler.__main__ import main
from networkguard.compiler.config import Config, ConfigError, Source, Target
from networkguard.compiler.fetch import FetchError, Response
from networkguard.compiler.run import run
from networkguard.compiler.store import KEEP, Store, StoreError

ROOT = Path(__file__).parents[3]
URL = "https://lists.example/ads"


def domains(start, stop):
    return {f"d{number}.example" for number in range(start, stop)}


def body(names):
    return "\n".join(f"||{name}^" for name in sorted(names)).encode()


class FakeFetcher:
    def __init__(self, names):
        self.reply = Response(body(names), "v1")
        self.etags = []

    def get(self, url, etag=None):
        self.etags.append(etag)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class Site:
    def __init__(self, root):
        source = Source("ads", URL, "MIT")
        target = Target("home", "esp32", ("ads",), max_domains=1000)
        self.config = Config({"ads": source}, {"home": target}, ("time.example",))
        self.store = Store(root)
        self.fetcher = FakeFetcher(domains(0, 100))

    def build(self, reply=None):
        if reply is not None:
            is_names = isinstance(reply, set)
            self.fetcher.reply = Response(body(reply), None) if is_names else reply
        sources, targets = run(self.config, self.store, self.fetcher, ["home"])
        return sources["ads"], targets["home"]

    @property
    def active(self):
        lines = self.store.active("home").decode().splitlines()[1:]
        return {line[2:-1] for line in lines}


@pytest.fixture
def site(tmp_path):
    return Site(tmp_path)


def test_first_run_then_unchanged(site):
    assert site.build()[1].status == "activated"
    assert site.active == domains(0, 100)
    assert site.build()[1].status == "unchanged"
    source, target = site.build(Response(None, "v1"))
    assert (source.status, target.status) == ("unchanged", "unchanged")
    assert site.fetcher.etags == [None, "v1", "v1"]


@pytest.mark.parametrize(
    "bad",
    [
        FetchError("HTTP 503"),
        Response(b"", None),
        Response(b"<html>\n<h1>Sorry</h1>\n</html>", None),
        Response(b"one.example\n" + b"<p>nonsense here</p>\n" * 5, None),
    ],
)
def test_bad_download_keeps_the_last_good_copy(site, bad):
    site.build()
    source, target = site.build(bad)
    assert (source.status, target.status) == ("stale", "unchanged")
    assert site.active == domains(0, 100)
    assert "last good copy" in target.warnings[0]


def test_nothing_to_fall_back_on(site):
    source, target = site.build(FetchError("HTTP 503"))
    assert (source.status, target.status) == ("missing", "rejected")
    assert site.store.active("home") is None


@pytest.mark.parametrize(
    ("names", "status"),
    [
        (domains(0, 130), "activated"),
        (domains(0, 150), "held"),
        (domains(0, 50), "held"),
        (domains(50, 150), "held"),  # same size, different content
    ],
)
def test_large_changes_are_held(site, names, status):
    site.build()
    result = site.build(names)[1]
    assert result.status == status
    assert site.active == (names if status == "activated" else domains(0, 100))


def test_large_change_after_editing_the_sources_is_expected(site):
    site.build()
    site.config.targets["home"] = Target(
        "home", "esp32", ("ads", "more"), max_domains=1000
    )
    site.config.sources["more"] = Source("more", "https://lists.example/more", "MIT")
    assert site.build(domains(0, 300))[1].status == "activated"
    assert site.build(domains(0, 600))[1].status == "held"


def test_held_version_can_be_approved(site):
    site.build()
    held = site.build(domains(0, 150))[1].sha256
    site.store.activate("home", held[:12])
    assert site.active == domains(0, 150)
    assert site.build()[1].status == "unchanged"
    assert site.build(domains(0, 160))[1].status == "activated"


def test_held_version_disappears_when_the_source_recovers(site):
    site.build()
    site.build(domains(0, 150))
    assert site.build(domains(0, 100))[1].status == "unchanged"
    assert len(site.store.state("home")["versions"]) == 1


def test_protected_or_oversized_list_is_rejected(site):
    site.build()
    assert site.build(domains(0, 100) | {"time.example"})[1].status == "rejected"
    assert site.build(domains(0, 1001))[1].status == "rejected"
    assert site.active == domains(0, 100)


def test_rollback_is_not_undone_by_the_next_run(site):
    first = site.build()[1].sha256
    site.build(domains(0, 110))
    site.store.activate("home", first)
    assert site.active == domains(0, 100)
    assert site.build()[1].status == "held"  # the version that was rolled back
    newest = site.build(domains(0, 112))[1]
    assert (newest.status, site.active) == ("held", domains(0, 100))
    site.store.activate("home", newest.sha256)
    assert site.build(domains(0, 114))[1].status == "activated"


def test_only_recent_versions_are_kept(site):
    for extra in range(KEEP + 4):
        site.build(domains(0, 100 + extra))
    assert len(site.store.state("home")["versions"]) == KEEP
    assert len(list(site.store.root.glob("lists/home/*.txt"))) == KEEP
    assert len(list(site.store.root.glob("sources/ads/*.gz"))) == KEEP


def test_rolled_back_version_survives_pruning(site):
    first = site.build()[1].sha256
    for extra in range(1, KEEP):
        site.build(domains(0, 100 + extra))
    site.store.activate("home", first)
    for extra in range(10, 20):
        site.build(domains(0, 100 + extra))
    assert site.active == domains(0, 100)


def test_changing_a_source_address_forgets_the_old_copy(site):
    site.build()
    site.config.sources["ads"] = Source("ads", "https://other.example/ads", "MIT")
    assert site.build(FetchError("HTTP 404"))[0].status == "missing"
    assert site.active == domains(0, 100)


def test_crash_before_the_last_step_keeps_the_old_version(site, monkeypatch):
    site.build()
    monkeypatch.setattr(Store, "_save_state", lambda *_: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError, match="disk"):
        site.build(domains(0, 110))
    monkeypatch.undo()
    assert site.active == domains(0, 100)
    assert site.build()[1].status == "activated"


def _hold_lock(root, ready, done):
    with Store(root).locked():
        ready.set()
        done.wait(20)


def test_only_one_run_at_a_time(site):
    context = multiprocessing.get_context("spawn")
    ready, done = context.Event(), context.Event()
    other = context.Process(target=_hold_lock, args=(site.store.root, ready, done))
    other.start()
    try:
        assert ready.wait(20)
        with pytest.raises(StoreError, match="in progress"):
            site.build()
    finally:
        done.set()
        other.join()


def test_activate_needs_one_clear_match(site):
    site.build()
    for prefix in ("", "zzz"):
        with pytest.raises(StoreError):
            site.store.activate("home", prefix)


# Configuration


def test_shipped_configuration_is_valid():
    config = configuration.load(ROOT / "policy/sources.toml")
    assert {"adguard-nsfw", "esp32-family"} <= config.targets.keys()


GOOD = """
protected = ["time.example"]
[sources.ads]
url = "https://lists.example/ads"
license = "MIT"
[targets.home]
format = "esp32"
sources = ["ads"]
"""


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("https://", "http://", "https"),
        ('["ads"]', '["adz"]', "unknown source"),
        ('["ads"]', '"ads"', "array"),
        ('"esp32"', '"pihole"', "format"),
        ('license = "MIT"', 'license = "MIT"\ncolour = "red"', "unknown colour"),
        ('["ads"]', '["ads"]\ntag = "user_child"', "tag"),
        ('["ads"]', '["ads"]\nmax_domains = 300000', "cannot exceed"),
        ('["ads"]', '["ads"]\nmax_domains = true', "positive"),
        ('["ads"]', '["ads"]\nendings = ["xxx"]', "ESP32"),
        ('["ads"]', '["ads"]\nendings = [".xxx"]', "without a dot"),
        ('["ads"]', '["ads"]\nendings = "xxx"', "array"),
        ("targets.home", 'targets."../home"', "lower-case"),
        ("time.example", "not a name", "not a domain"),
        ("[sources.ads]", "[sources.ads", "sources.toml"),
    ],
)
def test_configuration_mistakes_are_reported(tmp_path, old, new, message):
    path = tmp_path / "sources.toml"
    path.write_text(GOOD)
    configuration.load(path)
    path.write_text(GOOD.replace(old, new, 1))
    with pytest.raises(ConfigError, match=message):
        configuration.load(path)


def test_command_line(tmp_path, monkeypatch, capsys):
    path = tmp_path / "sources.toml"
    path.write_text(GOOD)
    fake = FakeFetcher(domains(0, 100))
    monkeypatch.setattr("networkguard.compiler.__main__.Fetcher", lambda: fake)

    def command(*words):
        code = main(["--config", str(path), "--data", str(tmp_path / "data"), *words])
        return code, capsys.readouterr()

    assert command("build")[0] == 0
    fake.reply = Response(body(domains(0, 200)), None)
    code, output = command("build")
    assert code == 1 and "held: 100% of the list changed" in output.out
    held = Store(tmp_path / "data").state("home")["versions"][0]["sha256"]
    assert "held" in command("status")[1].out
    assert command("activate", "home", held[:8])[0] == 0
    assert command("build", "--target", "nope")[0] == 2
