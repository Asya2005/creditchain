"""Перенавчання на нових даних: версія rf-v2 навчається на train+valid (800 записів), калібрується по out-of-fold
прогнозах, реєструється як нова версія (registry.json -> scripts/register-models.js) і порівнюється з rf-v1 на тих самих тестових даних.
   python ml/src/retrain.py"""
import json
import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from common import CalibratedModel, FEATURES, MODELS, ROOT, SEED, load_model, load_raw, save_model, sha256_hex, add_derived
from train import X_of, best_threshold, make_pipe, metrics, split

df = load_raw()
tr, va, te = split(df)
trva = pd.concat([tr, va]).reset_index(drop=True)
best = json.load(open(os.path.join(ROOT, "reports", "metrics.json"), encoding="utf-8"))["best_params"]["rf"]
pipe = make_pipe("rf", best)
oof = np.clip(cross_val_predict(pipe, X_of(trva), trva.bad, cv=StratifiedKFold(5, shuffle=True, random_state=SEED), method="predict_proba")[:, 1], 1e-4, 1 - 1e-4)
cal = LogisticRegression(C=1e6, max_iter=1000).fit(np.log(oof / (1 - oof)).reshape(-1, 1), trva.bad)
pipe.fit(X_of(trva), trva.bad)
cm = CalibratedModel(pipe, cal, trva, FEATURES)
thr = best_threshold(trva.bad.values, cm.predict_pd(trva.iloc[:0]) if False else cal.predict_proba(np.log(oof / (1 - oof)).reshape(-1, 1))[:, 1])
pt = cm.predict_pd(te)
m2 = metrics(te.bad.values, pt, thr)
v1 = load_model("rf-v1"); m1 = metrics(te.bad.values, v1.predict_pd(te), json.load(open(os.path.join(ROOT, "reports", "metrics.json"), encoding="utf-8"))["results"]["rf"]["threshold"])
info = save_model(cm, "rf-v2")
card = f"""# Картка моделі rf-v2

**Призначення:** перенавчена версія rf-v1: оцінка ймовірності дефолту; результат подається в LoanBook.
**Відмінність від rf-v1:** навчена на 800 записах (train+valid) замість 600; калібрування Platt за out-of-fold прогнозами 5-fold; поріг підібрано на тих самих out-of-fold прогнозах.
Гіперпараметри ті самі: {json.dumps(best, ensure_ascii=False)}.

## Метрики на тесті (200 записів, ті самі, що й для rf-v1)
ROC-AUC {m2['roc_auc']:.3f}; PR-AUC {m2['pr_auc']:.3f}; F1 {m2['f1']:.3f}; Brier {m2['brier']:.3f}; поріг схвалення pd ≤ {thr:.2f}.
Для порівняння rf-v1: ROC-AUC {m1['roc_auc']:.3f}; PR-AUC {m1['pr_auc']:.3f}; F1 {m1['f1']:.3f}; Brier {m1['brier']:.3f}.

## Обмеження
Дані ті самі (UCI German Credit), «нових» даних у сенсі часу немає: перенавчання показує процедуру, а не реальне покращення. Хеш файлу: {info['sha256']}.
"""
open(os.path.join(ROOT, "model_cards", "rf-v2.md"), "w", encoding="utf-8").write(card)
reg_path = os.path.join(MODELS, "registry.json")
reg = json.load(open(reg_path))
reg["rf-v2"] = {"versionId_name": "rf-v2", "modelHash": "0x" + info["sha256"], "cardHash": "0x" + sha256_hex(card.encode("utf-8")), "thresholdBps": int(round(thr * 10000)), "name": "rf-v2"}
json.dump(reg, open(reg_path, "w"), indent=2)
out = {"rf-v1": m1, "rf-v2": m2}
json.dump(out, open(os.path.join(ROOT, "reports", "retrain_compare.json"), "w"), indent=2, default=float)
print(json.dumps({k: {kk: round(vv, 4) for kk, vv in v.items() if isinstance(vv, float)} for k, v in out.items()}, indent=1))
