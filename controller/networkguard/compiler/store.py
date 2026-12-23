"""Keeps downloaded sources and compiled versions on disk.

    sources/<name>/meta.json, <sha256>.gz
    lists/<target>/state.json, <sha256>.txt

state.json is always written last and in one step, so a crash leaves the old state in force.
"""

import fcntl
import gzip
import hashlib
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

KEEP = 5


class StoreError(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _write_json(path: Path, value: Any) -> None:
    _write(path, json.dumps(value, indent=2).encode())


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


class Store:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / ".lock", "w") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise StoreError("another compiler run is in progress") from error
            yield

    # Sources

    def _source(self, name: str) -> Path:
        return self.root / "sources" / name

    def source_meta(self, name: str, url: str) -> dict[str, Any] | None:
        """The last good download, unless the source's address has changed since."""
        meta = _read_json(self._source(name) / "meta.json", None)
        return meta if meta and meta["url"] == url else None

    def read_source(self, name: str, sha256: str) -> bytes:
        return gzip.decompress((self._source(name) / f"{sha256}.gz").read_bytes())

    def save_source(self, name: str, url: str, body: bytes, etag: str | None) -> dict[str, Any]:
        folder = self._source(name)
        sha256 = hashlib.sha256(body).hexdigest()
        old = _read_json(folder / "meta.json", {"history": []})
        history = ([sha256] + [item for item in old["history"] if item != sha256])[:KEEP]
        _write(folder / f"{sha256}.gz", gzip.compress(body, 6, mtime=0))
        meta = {"url": url, "sha256": sha256, "etag": etag, "fetched": _now(), "history": history}
        _write_json(folder / "meta.json", meta)
        self._prune(folder, ".gz", set(history))
        return meta

    # Compiled lists

    def _list(self, target: str) -> Path:
        return self.root / "lists" / target

    def state(self, target: str) -> dict[str, Any]:
        """versions: newest first. pinned: a rollback is in force, so new versions are held."""
        return _read_json(
            self._list(target) / "state.json", {"active": None, "pinned": False, "versions": []}
        )

    def path(self, target: str, sha256: str) -> Path:
        return self._list(target) / f"{sha256}.txt"

    def active(self, target: str) -> bytes | None:
        sha256 = self.state(target)["active"]
        return self.path(target, sha256).read_bytes() if sha256 else None

    def definition(self, target: str) -> list[Any] | None:
        """The sources and settings that produced the active version."""
        state = self.state(target)
        active = [v for v in state["versions"] if v["sha256"] == state["active"]]
        return active[0]["report"].get("definition") if active else None

    def save(self, target: str, content: bytes, report: dict[str, Any], held: str | None) -> str:
        """Store a version, and use it at once unless there is a reason to hold it."""
        sha256 = hashlib.sha256(content).hexdigest()
        state = self.state(target)
        _write(self.path(target, sha256), content)
        others = [v for v in state["versions"] if v["sha256"] != sha256]
        version = {"sha256": sha256, "created": _now(), "held": held, "report": report}
        state["versions"] = [version, *others]
        if not held:
            state["active"] = sha256
        self._save_state(target, state)
        return sha256

    def clear_held(self, target: str) -> None:
        """Forget held versions, once the source is back to the version in use."""
        state = self.state(target)
        kept = [v for v in state["versions"] if not v["held"]]
        if len(kept) != len(state["versions"]):
            state["versions"] = kept
            self._save_state(target, state)

    def activate(self, target: str, prefix: str) -> str:
        """Use a stored version. Going back to an older one also pins it."""
        state = self.state(target)
        found = [v for v in state["versions"] if v["sha256"].startswith(prefix)]
        if len(found) != 1 or not prefix:
            raise StoreError(f"{target}: {len(found)} versions match {prefix!r}")
        version = found[0]
        # Without the pin, the next scheduled run would bring the bad version straight back.
        state["pinned"] = version is not state["versions"][0]
        version["held"] = None
        state["active"] = version["sha256"]
        self._save_state(target, state)
        return version["sha256"]

    def _save_state(self, target: str, state: dict[str, Any]) -> None:
        good = [v for v in state["versions"] if not v["held"]][:KEEP]
        held = [v for v in state["versions"] if v["held"]][:1]
        keep = {v["sha256"] for v in good + held} | {state["active"]}
        state["versions"] = [v for v in state["versions"] if v["sha256"] in keep]
        _write_json(self._list(target) / "state.json", state)
        self._prune(self._list(target), ".txt", keep)

    @staticmethod
    def _prune(folder: Path, suffix: str, keep: set[str | None]) -> None:
        for path in folder.glob(f"*{suffix}"):
            if path.stem not in keep:
                path.unlink(missing_ok=True)
