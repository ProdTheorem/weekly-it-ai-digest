"""Create the SQLite database from schema.sql."""
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SCHEMA = Path(__file__).with_name("schema.sql")


def init_db() -> Path:
    path = Path(os.getenv("DATABASE_PATH", "data/digest.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA.read_text())
    return path


if __name__ == "__main__":
    print(f"Database ready at {init_db()}")
