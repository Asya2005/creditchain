"""Е3: навантаження. N одночасних користувачів подають заявку; вимірюємо затримку «заявка → рішення в ланцюгу»
і пропускну здатність, знаходимо вузьке місце за журналом оракула.
   python experiments/e3_load.py 10,25,50,100 5"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from eth_account import Account
from web3 import Web3

from lib import Ctx, GOOD, ROOT, post_application, save

levels = [int(x) for x in sys.argv[1].split(",")]
repeats = int(sys.argv[2])
TAG = sys.argv[3] if len(sys.argv) > 3 else "before"
c = Ctx("localhost")
w3 = c.w3
LOG = os.path.join(ROOT, "oracle", "oracle.log")


def oracle_breakdown(since_loan_ids):
    rows = []
    for ln in open(LOG, encoding="utf-8"):
        try:
            m = json.loads(ln)["msg"]
        except Exception:
            continue
        if m.get("event") == "scored" and m["loan_id"] in since_loan_ids and "model_s" in m:
            rows.append(m)
    keys = ["api_get_s", "model_s", "chain_s", "post_s"]
    return {k: float(np.mean([r[k] for r in rows])) for k in keys} if rows else {}


def one_user(args):
    acct, app, t_start = args
    h = post_application(app)
    t_send = time.perf_counter()
    rc, _ = c.tx(acct, c.book.functions.requestLoan(Web3.to_wei(0.0001, "ether"), 30, bytes.fromhex(h[2:])))
    ev = c.book.events.LoanRequested().process_receipt(rc)[0]
    loan_id = ev["args"]["id"]
    c.wait_state_not(loan_id, 1, timeout=900, poll=0.2)
    return loan_id, time.perf_counter() - t_send


results = []
for n in levels:
    for rep in range(repeats):
        accts = [Account.create() for _ in range(n)]
        for a in accts:
            w3.provider.make_request("hardhat_setBalance", [a.address, hex(10**18)])
        apps = [{**GOOD, "credit_amount": 500 + (rep * 997 + i * 17 + n * 131) % 20000, "age": 20 + (i % 50)} for i in range(n)]
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=min(n, 64)) as ex:
            out = list(ex.map(one_user, [(a, ap, t0) for a, ap in zip(accts, apps)]))
        wall = time.perf_counter() - t0
        lat = np.array([o[1] for o in out])
        bd = oracle_breakdown({o[0] for o in out})
        r = {"users": n, "repeat": rep + 1, "wall_s": wall, "throughput_per_s": n / wall, "lat_p50_s": float(np.percentile(lat, 50)),
             "lat_p95_s": float(np.percentile(lat, 95)), "lat_max_s": float(lat.max()), "oracle_breakdown_s": bd}
        results.append(r)
        print(f"{n} корист., повтор {rep+1}: {wall:.1f} с, {n/wall:.2f} заявок/с, p50 {r['lat_p50_s']:.1f} с, p95 {r['lat_p95_s']:.1f} с, оракул {bd}", flush=True)
        save(f"e3_load_{TAG}", results)
save(f"e3_load_{TAG}", results)
