"""Banco SQLite: guarda o histórico de preços coletados (uma linha por coleta)."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import config


def connect(path=None) -> sqlite3.Connection:
    path = Path(path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute(
        """CREATE TABLE IF NOT EXISTS price_history (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               part_id TEXT NOT NULL,
               price_brl REAL NOT NULL,
               source TEXT NOT NULL,
               url TEXT,
               n_listings INTEGER,
               collected_at TEXT NOT NULL)"""
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_ph ON price_history(part_id, collected_at)")
    con.commit()
    return con


def save_price(con, part_id, price, source, url=None, n_listings=None, when=None):
    when = when or datetime.now(timezone.utc).isoformat(timespec="seconds")
    con.execute(
        "INSERT INTO price_history (part_id, price_brl, source, url, n_listings, collected_at)"
        " VALUES (?,?,?,?,?,?)",
        (part_id, float(price), source, url, n_listings, when),
    )
    con.commit()


def latest_prices(con) -> dict:
    """Retorna {part_id: {'price':..., 'source':..., 'date':...}} com a coleta mais recente."""
    rows = con.execute(
        """SELECT p.part_id, p.price_brl, p.source, p.collected_at
           FROM price_history p
           JOIN (SELECT part_id, MAX(collected_at) AS m FROM price_history GROUP BY part_id) t
             ON p.part_id = t.part_id AND p.collected_at = t.m"""
    ).fetchall()
    return {r["part_id"]: {"price": r["price_brl"], "source": r["source"], "date": r["collected_at"]}
            for r in rows}


def price_history(con, part_id) -> list:
    rows = con.execute(
        "SELECT collected_at, price_brl, source FROM price_history WHERE part_id=? ORDER BY collected_at",
        (part_id,),
    ).fetchall()
    return [dict(r) for r in rows]
