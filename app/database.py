import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import DATABASE_PATH


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS markets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                polymarket_id TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                slug TEXT,
                url TEXT,
                market_type TEXT NOT NULL DEFAULT 'binary',
                outcomes TEXT NOT NULL,
                token_ids TEXT NOT NULL,
                tracking INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_update TEXT,
                last_error TEXT
            );

            CREATE TABLE IF NOT EXISTS price_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market_id INTEGER NOT NULL,
                recorded_at TEXT NOT NULL,
                prices TEXT NOT NULL,
                FOREIGN KEY (market_id) REFERENCES markets(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_price_market_time
                ON price_records(market_id, recorded_at);
            """
        )


def db_size_bytes() -> int:
    p = Path(DATABASE_PATH)
    return p.stat().st_size if p.exists() else 0


def list_markets() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM markets ORDER BY created_at DESC"
        ).fetchall()
    return [_market_row(r) for r in rows]


def get_market(market_id: int) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM markets WHERE id = ?", (market_id,)).fetchone()
    return _market_row(row) if row else None


def add_market(data: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO markets (
                polymarket_id, title, slug, url, market_type,
                outcomes, token_ids, tracking, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                data["polymarket_id"],
                data["title"],
                data.get("slug"),
                data.get("url"),
                data.get("market_type", "binary"),
                json.dumps(data["outcomes"]),
                json.dumps(data["token_ids"]),
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM markets WHERE polymarket_id = ?", (data["polymarket_id"],)
        ).fetchone()
    return _market_row(row)


def set_tracking(market_id: int, tracking: bool) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        conn.execute(
            "UPDATE markets SET tracking = ? WHERE id = ?",
            (1 if tracking else 0, market_id),
        )
        row = conn.execute("SELECT * FROM markets WHERE id = ?", (market_id,)).fetchone()
    return _market_row(row) if row else None


def delete_market(market_id: int) -> bool:
    with get_db() as conn:
        conn.execute("DELETE FROM price_records WHERE market_id = ?", (market_id,))
        cur = conn.execute("DELETE FROM markets WHERE id = ?", (market_id,))
    return cur.rowcount > 0


def insert_price(market_id: int, prices: dict[str, float]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO price_records (market_id, recorded_at, prices) VALUES (?, ?, ?)",
            (market_id, now, json.dumps(prices)),
        )
        conn.execute(
            "UPDATE markets SET last_update = ?, last_error = NULL WHERE id = ?",
            (now, market_id),
        )


def set_market_error(market_id: int, error: str) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE markets SET last_error = ? WHERE id = ?",
            (error[:500], market_id),
        )


def get_tracked_markets() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM markets WHERE tracking = 1").fetchall()
    return [_market_row(r) for r in rows]


def get_price_history(market_id: int, limit: int = 5000) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT recorded_at, prices FROM price_records
            WHERE market_id = ? ORDER BY recorded_at ASC LIMIT ?
            """,
            (market_id, limit),
        ).fetchall()
    return [
        {"recorded_at": r["recorded_at"], "prices": json.loads(r["prices"])}
        for r in rows
    ]


def dashboard_stats() -> dict[str, Any]:
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM markets").fetchone()["c"]
        tracking = conn.execute(
            "SELECT COUNT(*) AS c FROM markets WHERE tracking = 1"
        ).fetchone()["c"]
        last = conn.execute(
            "SELECT MAX(last_update) AS m FROM markets"
        ).fetchone()["m"]
    return {
        "total_markets": total,
        "tracking_markets": tracking,
        "database_size_bytes": db_size_bytes(),
        "last_successful_update": last,
    }


def _market_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "polymarket_id": row["polymarket_id"],
        "title": row["title"],
        "slug": row["slug"],
        "url": row["url"],
        "market_type": row["market_type"],
        "outcomes": json.loads(row["outcomes"]),
        "token_ids": json.loads(row["token_ids"]),
        "tracking": bool(row["tracking"]),
        "created_at": row["created_at"],
        "last_update": row["last_update"],
        "last_error": row["last_error"],
    }
