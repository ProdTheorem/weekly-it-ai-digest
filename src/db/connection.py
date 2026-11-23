"""Open the SQLite database, creating tables if they don't exist yet."""
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path: str | os.PathLike | None = None) -> sqlite3.Connection:
    db_path = Path(path or os.getenv("DATABASE_PATH", "data/digest.db"))
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text())
    return conn
