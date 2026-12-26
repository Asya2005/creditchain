"""Е9б: скільки неправдивих відповідей в анкеті потрібно позичальнику, щоб модель схвалила ризиковану заявку (жадібний пошук)."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
import pandas as pd
from common import load_model, ALLOWED, NUM
from lib import save, GOOD

m = load_model("rf-v1")
thr = 0.15
risky = {**GOOD, "checking_status": "A11", "duration": 40, "credit_amount": 8000, "savings": "A61", "employment": "A72", "age": 24, "property": "A124", "housing": "A151", "credit_history": "A33"}
cur = dict(risky); path = []
pd0 = float(m.predict_pd(pd.DataFrame([cur]))[0])
while True:
    p = float(m.predict_pd(pd.DataFrame([cur]))[0])
    if p <= thr or len(path) >= 8: break
    best = None
    for f, vals in ALLOWED.items():
        if f in cur:
            for v in vals:
                if v != cur[f]:
                    q = float(m.predict_pd(pd.DataFrame([{**cur, f: v}]))[0])
                    if best is None or q < best[0]: best = (q, f, v)
    for f in NUM:
        if f in ("duration", "credit_amount"):
            for v in ([6, 12] if f == "duration" else [1000, 2000]):
                q = float(m.predict_pd(pd.DataFrame([{**cur, f: v}]))[0])
                if best is None or q < best[0]: best = (q, f, v)
    if best is None or best[0] >= p: break
    cur[best[1]] = best[2]; path.append({"feature": best[1], "new_value": best[2], "pd_after": round(best[0], 3)})
res = {"pd_initial": round(pd0, 3), "threshold": thr, "changes_needed": len(path), "path": path, "approved": float(m.predict_pd(pd.DataFrame([cur]))[0]) <= thr}
print(json.dumps(res, ensure_ascii=False, indent=1))
save("e9b_evasion", res)
