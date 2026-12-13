import os, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def db_file():
    return os.environ.get("BANK_DB") or str(Path(__file__).with_name("bank.db"))


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def new_id():
    return str(uuid.uuid4())


def get_db():
    conn = sqlite3.connect(db_file(), isolation_level=None, timeout=10)  # we control transactions ourselves
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn):
    # BEGIN IMMEDIATE takes the write lock before reading = SQLite's version of SELECT ... FOR UPDATE
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def init_db():
    conn = get_db()
    conn.executescript(Path(__file__).with_name("schema.sql").read_text())
    return conn
