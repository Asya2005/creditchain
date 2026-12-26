"""Сховище позаланцюгових даних (SQLite): анкети й пояснення рішень. У ланцюг іде лише SHA-256 анкети."""
import json
import os
import sqlite3
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml", "src"))
from common import canonical, sha256_hex  # noqa: E402


LOCK = threading.RLock()  # одне з'єднання SQLite використовується з пулу потоків FastAPI: звернення серіалізуємо


def connect(path: str | None = None):
    path = path or os.environ.get("CREDITCHAIN_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.sqlite"))
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS applications (hash TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS decisions (loan_id INTEGER, chain TEXT, body TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY (loan_id, chain));
    """)
    return con


def put_application(con, app: dict) -> str:
    with LOCK:
        h = sha256_hex(canonical(app))
        con.execute("INSERT OR IGNORE INTO applications VALUES (?,?,?)", (h, canonical(app), time.time()))
        con.commit()
        return h


def get_application(con, h: str):
    with LOCK:
        r = con.execute("SELECT body FROM applications WHERE hash=?", (h,)).fetchone()
        return json.loads(r["body"]) if r else None


def verify_application(con, h: str):
    with LOCK:
        r = con.execute("SELECT body FROM applications WHERE hash=?", (h,)).fetchone()
        if not r:
            return None
        return sha256_hex(r["body"])


def delete_application(con, h: str) -> bool:
    with LOCK:
        cur = con.execute("DELETE FROM applications WHERE hash=?", (h,))
        con.commit()
        return cur.rowcount > 0


def put_decision(con, loan_id: int, chain: str, body: dict):
    with LOCK:
        con.execute("INSERT OR REPLACE INTO decisions VALUES (?,?,?,?)", (loan_id, chain, json.dumps(body, ensure_ascii=False), time.time()))
        con.commit()


def get_decision(con, loan_id: int, chain: str):
    with LOCK:
        r = con.execute("SELECT body FROM decisions WHERE loan_id=? AND chain=?", (loan_id, chain)).fetchone()
        return json.loads(r["body"]) if r else None
