import sqlite3
from datetime import datetime

DB = "watchlist.db"

def _conn():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS watches(
        id INTEGER PRIMARY KEY, movie TEXT, city TEXT,
        last_result TEXT, last_checked TEXT)""")
    return c

def add(movie: str, city: str):
    with _conn() as c:
        c.execute("INSERT INTO watches(movie, city) VALUES (?, ?)", (movie, city))

def all_watches():
    with _conn() as c:
        return c.execute("SELECT id, movie, city FROM watches").fetchall()

def save_result(watch_id: int, result: str):
    with _conn() as c:
        c.execute("UPDATE watches SET last_result=?, last_checked=? WHERE id=?",
                  (result, datetime.now().isoformat(timespec="minutes"), watch_id))

def latest():
    with _conn() as c:
        return c.execute("SELECT movie, city, last_checked, last_result FROM watches").fetchall()

def remove(movie: str):
    with _conn() as c:
        c.execute("DELETE FROM watches WHERE lower(movie)=lower(?)", (movie,))

def list_all():
    with _conn() as c:
        rows = c.execute(
            "SELECT id, movie, city, last_checked, last_result FROM watches"
        ).fetchall()
    return [
        {"id": i, "movie": m, "city": ci, "last_checked": t, "last_result": r}
        for i, m, ci, t, r in rows
    ]