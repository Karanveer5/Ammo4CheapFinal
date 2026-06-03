"""SQLite storage. One table for listings (upserted per scrape) and one for
per-retailer scrape status (so the UI can show what's working / blocked)."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import settings

_local = threading.local()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    """Thread-local connection (APScheduler runs jobs on worker threads)."""
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(settings.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        _local.conn = c
    return c


def init_db() -> None:
    c = _conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS listings (
            id              TEXT PRIMARY KEY,   -- hash(retailer_key + product_url)
            retailer_key    TEXT NOT NULL,
            retailer_name   TEXT NOT NULL,
            caliber_key     TEXT NOT NULL,
            title           TEXT NOT NULL,
            price           REAL,
            currency        TEXT DEFAULT 'CAD',
            round_count     INTEGER,            -- NULL => unknown count
            price_per_round REAL,               -- NULL when round_count unknown
            brand           TEXT,
            grain           INTEGER,
            bullet_type     TEXT,
            casing          TEXT,
            product_url     TEXT NOT NULL,
            image_url       TEXT,
            in_stock        INTEGER,            -- 1/0/NULL
            last_updated    TEXT NOT NULL,      -- ISO ts of last successful scrape
            first_seen      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_listings_caliber ON listings(caliber_key);
        CREATE INDEX IF NOT EXISTS idx_listings_retailer ON listings(retailer_key);

        CREATE TABLE IF NOT EXISTS retailer_status (
            retailer_key   TEXT PRIMARY KEY,
            retailer_name  TEXT NOT NULL,
            enabled        INTEGER NOT NULL,
            last_run       TEXT,
            status         TEXT,               -- ok | blocked | error | skipped | stub
            message        TEXT,
            listing_count  INTEGER DEFAULT 0
        );
        """
    )
    c.commit()


def upsert_listings(rows: List[Dict[str, Any]]) -> int:
    """Insert or update a batch of listing dicts. Returns rows written."""
    if not rows:
        return 0
    c = _conn()
    now = _now_iso()
    sql = """
    INSERT INTO listings (
        id, retailer_key, retailer_name, caliber_key, title, price, currency,
        round_count, price_per_round, brand, grain, bullet_type, casing,
        product_url, image_url, in_stock, last_updated, first_seen
    ) VALUES (
        :id, :retailer_key, :retailer_name, :caliber_key, :title, :price, :currency,
        :round_count, :price_per_round, :brand, :grain, :bullet_type, :casing,
        :product_url, :image_url, :in_stock, :last_updated, :first_seen
    )
    ON CONFLICT(id) DO UPDATE SET
        title=excluded.title, price=excluded.price, currency=excluded.currency,
        round_count=excluded.round_count, price_per_round=excluded.price_per_round,
        brand=excluded.brand, grain=excluded.grain, bullet_type=excluded.bullet_type,
        casing=excluded.casing, image_url=excluded.image_url, in_stock=excluded.in_stock,
        caliber_key=excluded.caliber_key, last_updated=excluded.last_updated
    """
    for r in rows:
        r.setdefault("currency", "CAD")
        r.setdefault("first_seen", now)
        r["last_updated"] = now
    c.executemany(sql, rows)
    c.commit()
    return len(rows)


def delete_stale(retailer_key: str, keep_ids: List[str]) -> int:
    """Remove listings for a retailer that were NOT seen in the latest scrape
    (so sold-out / delisted products drop off). If keep_ids is empty we do
    nothing (a failed scrape shouldn't wipe good data)."""
    if not keep_ids:
        return 0
    c = _conn()
    placeholders = ",".join("?" for _ in keep_ids)
    cur = c.execute(
        f"DELETE FROM listings WHERE retailer_key=? AND id NOT IN ({placeholders})",
        [retailer_key, *keep_ids],
    )
    c.commit()
    return cur.rowcount


def update_status(retailer_key: str, retailer_name: str, enabled: bool,
                  status: str, message: str = "", listing_count: int = 0) -> None:
    c = _conn()
    c.execute(
        """
        INSERT INTO retailer_status (retailer_key, retailer_name, enabled, last_run, status, message, listing_count)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(retailer_key) DO UPDATE SET
            retailer_name=excluded.retailer_name, enabled=excluded.enabled,
            last_run=excluded.last_run, status=excluded.status,
            message=excluded.message, listing_count=excluded.listing_count
        """,
        (retailer_key, retailer_name, 1 if enabled else 0, _now_iso(), status, message, listing_count),
    )
    c.commit()


def get_listings(caliber_key: str) -> Dict[str, List[Dict[str, Any]]]:
    """Return {'priced': [...sorted by ppr asc], 'unknown_count': [...]} for a
    calibre. Out-of-stock items are kept but sorted after in-stock ones."""
    c = _conn()
    rows = c.execute(
        "SELECT * FROM listings WHERE caliber_key=?",
        (caliber_key,),
    ).fetchall()
    priced, unknown = [], []
    for row in rows:
        d = dict(row)
        if d.get("price_per_round") is not None:
            priced.append(d)
        else:
            unknown.append(d)
    # In-stock first (NULL stock treated as in-stock), then cheapest per round.
    priced.sort(key=lambda d: (0 if d.get("in_stock") in (1, None) else 1, d["price_per_round"]))
    unknown.sort(key=lambda d: (d.get("price") if d.get("price") is not None else 1e9))
    return {"priced": priced, "unknown_count": unknown}


def get_status() -> List[Dict[str, Any]]:
    c = _conn()
    rows = c.execute("SELECT * FROM retailer_status ORDER BY retailer_name").fetchall()
    return [dict(r) for r in rows]


def count_for_retailer(retailer_key: str) -> int:
    c = _conn()
    row = c.execute(
        "SELECT COUNT(*) AS n FROM listings WHERE retailer_key=?", (retailer_key,)
    ).fetchone()
    return row["n"] if row else 0


def caliber_counts() -> Dict[str, int]:
    c = _conn()
    rows = c.execute(
        "SELECT caliber_key, COUNT(*) AS n FROM listings GROUP BY caliber_key"
    ).fetchall()
    return {r["caliber_key"]: r["n"] for r in rows}
