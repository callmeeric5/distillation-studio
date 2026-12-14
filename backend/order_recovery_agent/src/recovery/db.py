import fcntl
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


def rows(db, sql, *args):
    return db.execute(sql, args).fetchall()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.open() as db:
            db.executescript(Path(__file__).with_name("schema.sql").read_text())

    @contextmanager
    def claim(self, cid):
        """One local worker per case, without holding SQLite open during inference.

        The kernel releases this lock on close or process death. Never unlink
        a live lock file: another worker must always open the same inode.
        """
        folder = self.path.resolve().parent / ".case-locks"
        folder.mkdir(exist_ok=True)
        with (folder / digest([self.path.resolve().name, cid])).open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True

    @contextmanager
    def open(self, write=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = lambda c, r: dict(zip([x[0] for x in c.description], r, strict=False))
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()  # uncommitted changes roll back on exceptions
