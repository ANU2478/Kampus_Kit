import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.engine import URL

# Resolve configuration and database files relative to this project, never the
# shell's current working directory. This keeps copied project folders portable.
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")
_NEW_DB = BASE_DIR / "kampuskit.db"
_LEGACY_DB = BASE_DIR / "omni360.db"


def _account_score(path: Path) -> tuple[int, int]:
    """Return (credentialed accounts, total accounts) without changing a DB."""
    try:
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1) as connection:
            credentialed = 0
            total = 0
            for table in ("students", "faculty", "admins"):
                exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone()
                if not exists:
                    continue
                columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                if "password_hash" in columns:
                    rows = connection.execute(
                        f"SELECT COUNT(*), SUM(CASE WHEN COALESCE(password_hash, '') <> '' THEN 1 ELSE 0 END) FROM {table}"
                    ).fetchone()
                    total += rows[0] or 0
                    credentialed += rows[1] or 0
                else:
                    total += connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            return credentialed, total
    except (OSError, sqlite3.Error, ValueError):
        return -1, -1


def _resolve_database_path() -> Path:
    configured_path = os.getenv("KAMPUSKIT_DATABASE_PATH", "").strip()
    if configured_path:
        path = Path(configured_path).expanduser()
        return (path if path.is_absolute() else BASE_DIR / path).resolve()

    existing = [path for path in (_NEW_DB, _LEGACY_DB) if path.is_file()]
    if existing:
        # Prefer the DB carrying the most activated accounts. This avoids a
        # stale/empty kampuskit.db masking valid records in legacy omni360.db.
        # Ties keep the current filename first for predictable upgrades.
        return max(existing, key=_account_score)
    return _NEW_DB


DATABASE_PATH = _resolve_database_path()
DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"
engine = create_engine(
    URL.create("sqlite", database=DATABASE_PATH.as_posix()),
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
