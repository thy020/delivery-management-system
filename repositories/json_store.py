"""JSON unit of work with process locking and recoverable multi-file commits.

The journal is written first. A restart completes any interrupted commit before
returning records, so accepting a quote cannot leave half a delivery transaction.
Suitable for this local assignment; use a database for a hosted deployment.
"""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
from threading import RLock
import tempfile


class PersistenceError(RuntimeError):
    pass


class JsonStore:
    collections = ("customers", "delivery_requests", "quotes", "deliveries", "users", "staff", "allocations")

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self.journal = self.directory / ".transaction.json"
        with self.transaction():
            pass

    def _read(self, path):
        if not path.exists():
            return []
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PersistenceError(f"Cannot read {path.name}; repair or restore the file before starting.") from exc
        if not isinstance(value, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("id"), str) for row in value
        ):
            raise PersistenceError(f"{path.name} must contain an array of records with string IDs.")
        if len({row["id"] for row in value}) != len(value):
            raise PersistenceError(f"Duplicate IDs found in {path.name}.")
        return value

    def _atomic_write(self, path, value):
        fd, temporary = tempfile.mkstemp(prefix=".write-", suffix=".tmp", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _recover(self):
        if not self.journal.exists():
            return
        try:
            changes = json.loads(self.journal.read_text(encoding="utf-8"))
            if not isinstance(changes, dict) or not changes or set(changes) - set(self.collections):
                raise ValueError
            for name, rows in changes.items():
                if not isinstance(rows, list):
                    raise ValueError
                self._atomic_write(self.directory / f"{name}.json", rows)
            self.journal.unlink()
        except (OSError, ValueError) as exc:
            raise PersistenceError("Cannot recover the pending JSON transaction.") from exc

    @contextmanager
    def transaction(self):
        with self._lock, (self.directory / ".store.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                if not lock.read(1):
                    lock.write(b"0")
                    lock.flush()
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                self._recover()
                records = {name: self._read(self.directory / f"{name}.json") for name in self.collections}
                original = deepcopy(records)
                yield records
                changes = {name: records[name] for name in self.collections if records[name] != original[name]}
                if changes:
                    try:
                        self._atomic_write(self.journal, changes)
                        self._recover()
                    except OSError as exc:
                        raise PersistenceError("Cannot save the JSON transaction.") from exc
            finally:
                if os.name == "nt":
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def snapshot(self):
        with self.transaction() as records:
            return deepcopy(records)
