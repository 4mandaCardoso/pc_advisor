"""Avaliações privadas e correções explícitas no SQLite local."""
from contextlib import closing

from src import db, nlu


def connection():
    con = db.connect()
    con.execute("""CREATE TABLE IF NOT EXISTS advisor_feedback (
        id INTEGER PRIMARY KEY,
        question TEXT NOT NULL,
        normalized TEXT NOT NULL,
        rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
        correction TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    return con


def save(question, rating, correction=""):
    with closing(connection()) as con, con:
        con.execute("""INSERT INTO advisor_feedback(question, normalized, rating, correction)
                       VALUES (?, ?, ?, ?)""",
                    (question, nlu.normalize(question).strip(), rating, correction.strip()))


def lookup(question):
    with closing(connection()) as con:
        row = con.execute("""SELECT correction FROM advisor_feedback
                             WHERE normalized = ? AND correction <> ''
                             ORDER BY id DESC LIMIT 1""",
                          (nlu.normalize(question).strip(),)).fetchone()
    return row["correction"] if row else None


def corrections():
    with closing(connection()) as con:
        rows = con.execute("SELECT question, correction FROM advisor_feedback WHERE correction <> '' "
                           "ORDER BY id DESC LIMIT 400").fetchall()
        latest = {}
        for row in rows:
            latest.setdefault(nlu.normalize(row["question"]).strip(), row["correction"])
        return tuple(latest.items())
