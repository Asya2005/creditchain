"""Централізований варіант головного сценарію (для порівняння з блокчейном): звичайний сервер і база даних.
Та сама модель; рішення зберігається в SQLite; кредитор/позичальник працюють з записом через API.
   uvicorn experiments.central.server:app --port 8100"""
import json
import os
import sqlite3
import sys
import threading
import time

from fastapi import FastAPI, HTTPException

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
from common import load_model, validate_application  # noqa: E402
import pandas as pd  # noqa: E402

app = FastAPI(title="Централізований аналог CreditChain")
DB = os.environ.get("CENTRAL_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "central.sqlite"))
con = sqlite3.connect(DB, check_same_thread=False)
con.execute("CREATE TABLE IF NOT EXISTS loans (id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT, principal REAL, days INTEGER, pd REAL, decision TEXT, state TEXT, ts REAL)")
con.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, loan_id INTEGER, event TEXT, ts REAL)")
LOCK = threading.Lock()  # те саме обмеження SQLite, що й в API: одне з'єднання на потоки
MODEL = load_model("rf-v1")
THRESHOLD = 0.15


@app.post("/loans")
def create(body: dict):
    a, principal, days = body["application"], body["principal"], body["days"]
    if validate_application(a):
        raise HTTPException(422, "некоректна анкета")
    pd_ = float(MODEL.predict_pd(pd.DataFrame([a]))[0])
    decision = "approved" if pd_ <= THRESHOLD else "rejected"
    with LOCK:
        cur = con.execute("INSERT INTO loans (app, principal, days, pd, decision, state, ts) VALUES (?,?,?,?,?,?,?)",
                          (json.dumps(a), principal, days, pd_, decision, decision, time.time()))
        con.execute("INSERT INTO audit (loan_id, event, ts) VALUES (?,?,?)", (cur.lastrowid, "scored:" + decision, time.time()))
        con.commit()
    return {"id": cur.lastrowid, "pd": pd_, "decision": decision}


@app.post("/loans/{loan_id}/{action}")
def act(loan_id: int, action: str):
    st = {"fund": ("approved", "funded"), "repay": ("funded", "repaid")}.get(action)
    if not st:
        raise HTTPException(404)
    with LOCK:
        r = con.execute("UPDATE loans SET state=? WHERE id=? AND state=?", (st[1], loan_id, st[0]))
        if r.rowcount == 0:
            raise HTTPException(409, "недозволений перехід")
        con.execute("INSERT INTO audit (loan_id, event, ts) VALUES (?,?,?)", (loan_id, action, time.time()))
        con.commit()
    return {"ok": True}


@app.get("/loans/{loan_id}")
def get(loan_id: int):
    with LOCK:
        r = con.execute("SELECT id, pd, decision, state FROM loans WHERE id=?", (loan_id,)).fetchone()
    if not r:
        raise HTTPException(404)
    return {"id": r[0], "pd": r[1], "decision": r[2], "state": r[3]}
