"""Е8: порівняння з централізованим рішенням (сервер + SQLite, та сама модель).
   python experiments/e8_central.py   (запускає центральний сервер на :8100 і зупиняє його по завершенні)"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests

from lib import GOOD, ROOT, save

env = {**os.environ, "CENTRAL_DB": os.path.join(ROOT, "experiments", "central", "central_bench.sqlite")}
if os.path.exists(env["CENTRAL_DB"]):
    os.remove(env["CENTRAL_DB"])
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "experiments.central.server:app", "--port", "8100"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
URL = "http://127.0.0.1:8100"
try:
    for _ in range(60):
        try:
            requests.get(URL + "/openapi.json", timeout=1); break
        except Exception:
            time.sleep(0.5)
    out = {"scenario_latency_s": [], "tamper": {}, "throughput": []}
    # повний сценарій: заявка+оцінка → фінансування → повернення (N=20)
    for i in range(20):
        app = {**GOOD, "credit_amount": 1000 + i}
        t0 = time.perf_counter()
        r = requests.post(URL + "/loans", json={"application": app, "principal": 0.0003, "days": 30}).json()
        requests.post(f"{URL}/loans/{r['id']}/fund"); requests.post(f"{URL}/loans/{r['id']}/repay")
        out["scenario_latency_s"].append(time.perf_counter() - t0)
    print("повний сценарій централізовано: p50 %.3f с" % np.percentile(out["scenario_latency_s"], 50))
    # пропускна здатність за паралельних користувачів
    def one(i):
        t0 = time.perf_counter()
        requests.post(URL + "/loans", json={"application": {**GOOD, "credit_amount": 2000 + i}, "principal": 0.0003, "days": 30}).raise_for_status()
        return time.perf_counter() - t0
    for n in (10, 50, 100):
        reps = []
        for rep in range(5):
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=min(n, 64)) as ex:
                lat = list(ex.map(one, range(n * rep, n * rep + n)))
            wall = time.perf_counter() - t0
            reps.append({"users": n, "wall_s": wall, "throughput_per_s": n / wall, "lat_p50_s": float(np.percentile(lat, 50)), "lat_p95_s": float(np.percentile(lat, 95))})
        out["throughput"] += reps
        print(n, "корист.: %.1f заявок/с, p95 %.2f с" % (np.mean([r["throughput_per_s"] for r in reps]), np.mean([r["lat_p95_s"] for r in reps])))
    # можливість непомітно змінити дані: адміністратор БД змінює рішення «відхилено» на «схвалено»
    import sqlite3
    risky = {**GOOD, "checking_status": "A11", "duration": 48, "credit_amount": 9000, "savings": "A61", "employment": "A72", "age": 23, "property": "A124"}
    r = requests.post(URL + "/loans", json={"application": risky, "principal": 0.0003, "days": 30}).json()
    before = requests.get(f"{URL}/loans/{r['id']}").json()
    con = sqlite3.connect(env["CENTRAL_DB"]); con.execute("UPDATE loans SET decision='approved', state='approved', pd=0.01 WHERE id=?", (r["id"],)); con.commit(); con.close()
    after = requests.get(f"{URL}/loans/{r['id']}").json()
    out["tamper"] = {"before": before, "after": after, "detected_by_system": False, "audit_rows_mention_change": False}
    print("підміна рішення в БД:", before["decision"], "→", after["decision"], "(система цього не помітила)")
finally:
    srv.terminate()
save("e8_central", out)
