import random

import pytest

from networkguard.compiler.build import ESP32_MAX_NAME, change, emit, merge, problems
from networkguard.compiler.config import Rule, Target
from networkguard.compiler.domains import covered, normalise, without_covered
from networkguard.compiler.parse import parse


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Example.COM", "example.com"),
        ("example.com.", "example.com"),
        ("bücher.example", "xn--bcher-kva.example"),
        ("xn--bcher-kva.example", "xn--bcher-kva.example"),
        ("a_b.example.com", "a_b.example.com"),
        ("example.xn--p1ai", "example.xn--p1ai"),
        ("192.168.1.1", None),
        ("localhost", None),
        ("com", None),
        ("a..com", None),
        ("exa mple.com", None),
        ("*.example.com", None),
        ("example.com/path", None),
        ("a" * 64 + ".com", None),
        (".".join(["a" * 60] * 5) + ".com", None),
        ("", None),
    ],
)
def test_normalise(raw, expected):
    assert normalise(raw) == expected


def test_covered_matches_whole_labels_only():
    names = {"example.com"}
    assert covered("example.com", names)
    assert covered("a.b.example.com", names)
    assert not covered("notexample.com", names)
    assert not covered("com", names)


def test_every_list_format():
    result = parse(
        """
        ! comment
        # comment
        [Adblock Plus]
        0.0.0.0 hosts.example second.example # note
        127.0.0.1 localhost
        plain.example
        *.wild.example
        ||adblock.example^
        ||important.example^$important
        ||pipe.example^|
        """.splitlines()
    )
    names = "hosts second plain wild adblock important pipe".split()
    assert result.domains == {f"{name}.example" for name in names}
    assert result.skipped == 1  # localhost


@pytest.mark.parametrize(
    "line",
    [
        "||example.com^$third-party",
        "||example.com^$ctag=device_tv",
        "||example.com/ads",
        "||exam*ple.com^",
        "/regex.*/",
        "example.com##.banner",
        "@@example.com",
        "<html><body>Not found</body></html>",
        "10.0.0.1 example.com",
    ],
)
def test_rules_dns_cannot_apply_are_skipped(line):
    result = parse([line])
    assert (result.domains, result.skipped) == (set(), 1)


def test_exceptions_and_badfilter():
    lines = "||a.example^ ||x.a.example^ ||b.example^ ||c.example^ ||y.c.example^".split()
    result = parse([*lines, "@@||a.example^", "||b.example^$badfilter", "@@||z.c.example^"])
    assert result.domains == {"c.example", "y.c.example"}
    assert result.unapplied_exceptions == 1


def test_exception_in_one_list_does_not_unblock_another():
    advertising = parse(["||ads.example^", "@@||adult.example^"])
    adult = parse(["||adult.example^"])
    compiled = merge(Target("t", "esp32", ()), [advertising.domains, adult.domains])
    assert compiled.is_blocked("adult.example")


def esp32(*rules, **options):
    return Target("esp32-test", "esp32", (), rules=rules, **options)


def test_allow_below_a_blocked_domain_becomes_an_exception():
    compiled = merge(esp32(Rule("allow", "ok.example.com")), [{"example.com", "x.ok.example.com"}])
    assert compiled.blocks == {"example.com"}
    assert compiled.allows == {"ok.example.com"}
    assert not compiled.is_blocked("x.ok.example.com")
    assert compiled.is_blocked("other.example.com")


def test_allow_beats_block_at_the_same_level():
    rules = Rule("allow", "example.com"), Rule("block", "ads.example.com")
    compiled = merge(esp32(*rules), [{"example.com"}])
    assert (compiled.blocks, compiled.allows) == (set(), set())


def test_long_name_does_not_hide_shorter_entries():
    long = ".".join(["a" * 50, "b" * 50, "example.com"])
    compiled = merge(esp32(), [{long, "example.net"}])
    assert compiled.blocks == {"example.net"}
    assert compiled.dropped_long == 1
    assert merge(Target("t", "adguard", ()), [{long}]).blocks == {long}
    assert len(long) > ESP32_MAX_NAME


def firmware_blocks(name, content):
    """The matching rule of ESP32_AdBlocker: the most specific entry decides."""
    entries = set(content.decode().splitlines()[1:])
    while "." in name:
        if f"@@||{name}^" in entries:
            return False
        if f"||{name}^" in entries:
            return True
        name = name.partition(".")[2]
    return False


def adguard_blocks(name, content):
    """The matching rule of AdGuard Home: any matching allow wins."""
    lines = content.decode().splitlines()[1:]
    allows = {line[4:-1] for line in lines if line.startswith("@@")}
    blocks = {line[2:-1] for line in lines if line.startswith("||")}
    return covered(name, blocks) and not covered(name, allows)


def test_random_policies_mean_the_same_everywhere():
    rng = random.Random(1)
    names = [
        ".".join(rng.choice("abc") for _ in range(depth)) + ".example"
        for depth in (1, 2, 3, 4)
        for _ in range(40)
    ]
    for _ in range(300):
        listed = set(rng.sample(names, 25))
        rules = [
            Rule(rng.choice(("allow", "block")), rng.choice(names)) for _ in range(rng.randrange(6))
        ]
        blocked = listed | {rule.domain for rule in rules if rule.action == "block"}
        allowed = {rule.domain for rule in rules if rule.action == "allow"}
        target = esp32(*rules)
        compiled = merge(target, [listed])
        content = emit(target, compiled)
        assert compiled.blocks == without_covered(compiled.blocks)
        for name in names:
            expected = covered(name, blocked) and not covered(name, allowed)
            assert compiled.is_blocked(name) == expected
            assert firmware_blocks(name, content) == expected
            assert adguard_blocks(name, content) == expected


def test_problems():
    def check(target, blocks, protected=("time.example",)):
        return " ".join(problems(target, merge(target, [blocks]), protected))

    assert check(esp32(), {"a.example"}) == ""
    assert "empty" in check(esp32(), set())
    assert "limit is 1" in check(esp32(max_domains=1), {"a.example", "b.example"})
    assert check(esp32(max_domains=2), {"a.example", "b.example"}) == ""
    assert "protected" in check(esp32(), {"time.example"})
    assert "protected" in check(esp32(), {"example.org"}, ("sub.example.org",))
    assert check(esp32(), {"sub.time.example"}) == ""
    assert check(esp32(Rule("allow", "time.example")), {"time.example", "a.example"}) == ""


def test_exceptions_count_towards_the_esp32_limit():
    target = esp32(Rule("allow", "ok.a.example"), max_domains=1)
    assert problems(target, merge(target, [{"a.example"}]), ())


def test_change_notices_swapped_content():
    assert change({"a", "b"}, {"c", "d"}) == 1
    assert change({"a", "b", "c", "d"}, {"a", "b", "c", "e"}) == 0.25


def test_whole_endings():
    target = Target("t", "adguard", (), tag="user_child", endings=("xxx",))
    compiled = merge(target, [{"a.xxx", "b.a.xxx", "xxx.example"}])
    assert compiled.blocks == {"xxx.example"}
    assert compiled.entries == 2
    assert compiled.is_blocked("anything.xxx")
    assert not compiled.is_blocked("notxxx.example")
    assert emit(target, compiled).decode().splitlines()[1:] == [
        "||xxx^$ctag=user_child",
        "||xxx.example^$ctag=user_child",
    ]
    assert problems(target, compiled, ("time.example",)) == []
    assert problems(target, compiled, ("time.xxx",))


def test_a_list_cannot_block_a_whole_ending():
    assert parse(["||com^", "com", "*.com", "0.0.0.0 com"]).domains == set()


def test_emit_is_stable_and_tagged():
    target = Target("adguard-nsfw", "adguard", (), tag="user_child")
    content = emit(target, merge(target, [{"b.example", "a.example"}]))
    assert content == (
        b"! NetworkGuard adguard-nsfw\n"
        b"||a.example^$ctag=user_child\n"
        b"||b.example^$ctag=user_child\n"
    )
