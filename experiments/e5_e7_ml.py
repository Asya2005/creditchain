"""Е5-Е7: значущість різниці моделей, стійкість до спотворень, залежність якості від обсягу даних, дрейф даних.
   python experiments/e5_e7_ml.py"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
from sklearn.metrics import roc_auc_score, recall_score

from common import CAT_ALL, FEATURES, NUM, SEED, HARD_RANGE, load_model, load_raw
from plots import C, save as savefig
from train import X_of, fit, make_pipe, split, platt, best_threshold
from lib import save

df = load_raw()
tr, va, te = split(df)
trva = pd.concat([tr, va]).reset_index(drop=True)
M = json.load(open(os.path.join(ROOT, "ml", "reports", "metrics.json"), encoding="utf-8"))
best, res = M["best_params"], M["results"]
cv = json.load(open(os.path.join(ROOT, "ml", "reports", "cv_scores.json")))
names = {"baseline": "Базовий метод", "lr": "Лог. регресія", "rf": "Random Forest", "mlp": "MLP"}
kinds = ["baseline", "lr", "rf", "mlp"]
models = {k: load_model(f"{k}-v1") for k in kinds}
y = te.bad.values
out = {}

# ---------------------------------------------------------------- Е5: значущість
def nb_ttest(a, b, n_test_over_train=0.25):
    d = np.array(a) - np.array(b); k = len(d)
    t = d.mean() / np.sqrt((1 / k + n_test_over_train) * d.var(ddof=1))
    return float(d.mean()), float(t), float(2 * stats.t.sf(abs(t), k - 1))

pairs = [("rf", "baseline"), ("rf", "lr"), ("rf", "mlp"), ("lr", "baseline"), ("mlp", "baseline")]
sig = []
preds = {k: models[k].predict_pd(te) for k in kinds}
rng = np.random.default_rng(SEED)
for a, b in pairs:
    md, t, p = nb_ttest(cv[a], cv[b])
    w = stats.wilcoxon(cv[a], cv[b])
    boot = []
    for _ in range(2000):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max(): continue
        boot.append(roc_auc_score(y[i], preds[a][i]) - roc_auc_score(y[i], preds[b][i]))
    thr = lambda k: res[k]["threshold"]
    ca, cb = (preds[a] > thr(a)) == y, (preds[b] > thr(b)) == y
    n01, n10 = int((ca & ~cb).sum()), int((~ca & cb).sum())
    mcn = stats.binomtest(n01, n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
    sig.append({"a": a, "b": b, "cv_mean_diff_auc": md, "nb_t": t, "nb_p": p, "wilcoxon_p": float(w.pvalue),
                "test_auc_diff": float(roc_auc_score(y, preds[a]) - roc_auc_score(y, preds[b])), "boot_ci95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                "mcnemar_p": float(mcn), "mcnemar_a_only": n01, "mcnemar_b_only": n10})
    print(f"{a} vs {b}: ΔAUC(CV) {md:+.3f}, NB p={p:.3f}, Wilcoxon p={w.pvalue:.3f}, boot CI {np.percentile(boot,2.5):+.3f}..{np.percentile(boot,97.5):+.3f}")
out["significance"] = sig
fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4))
ax[0].boxplot([cv[k] for k in kinds], tick_labels=[names[k] for k in kinds], showmeans=True)
ax[0].set_ylabel("ROC-AUC (15 фолдів: 5-fold × 3 повтори)"); ax[0].set_title("Розкид якості по фолдах")
yl = [f"{names[a]} − {names[b]}" for a, b, *_ in [(s["a"], s["b"]) for s in sig]]
lo = [s["boot_ci95"][0] for s in sig]; hi = [s["boot_ci95"][1] for s in sig]; mid = [s["test_auc_diff"] for s in sig]
ax[1].errorbar(mid, range(len(sig)), xerr=[np.array(mid) - lo, np.array(hi) - mid], fmt="o", color=C["rf"], capsize=4)
ax[1].axvline(0, color="gray", ls=":"); ax[1].set_yticks(range(len(sig)), yl, fontsize=8); ax[1].invert_yaxis()
ax[1].set_xlabel("Різниця ROC-AUC на тесті з 95 % довірчим інтервалом (bootstrap)"); ax[1].set_title("Чи значуща різниця між моделями?")
savefig(fig, "exp-05-significance")

# ---------------------------------------------------------------- Е6: стійкість до спотворень
def distort(X, kind, level, rng):
    X = X.copy()
    if kind == "noise":
        for f in NUM:
            if f in FEATURES:
                lo, hi = HARD_RANGE[f]
                X[f] = np.clip(X[f] + rng.normal(0, level * df[f].std(), len(X)), lo, hi)
    else:
        for f in CAT_ALL:
            if f in FEATURES:
                m = rng.random(len(X)) < level
                X.loc[m, f] = rng.choice(sorted(df[f].unique()), m.sum())
    return X

rob = {}
levels = {"noise": [0.0, 0.1, 0.25, 0.5], "flip": [0.0, 0.05, 0.15, 0.30]}
for kind, lv in levels.items():
    for k in kinds:
        rows = []
        for L in lv:
            aucs, recs = [], []
            for rep in range(20 if L else 1):
                rr = np.random.default_rng(SEED + rep)
                Xd = distort(te[FEATURES], kind, L, rr) if L else te[FEATURES]
                p = models[k].predict_pd(Xd.assign(bad=0))
                aucs.append(roc_auc_score(y, p)); recs.append(recall_score(y, (p > res[k]["threshold"]).astype(int)))
            rows.append({"level": L, "auc_mean": float(np.mean(aucs)), "auc_std": float(np.std(aucs)), "recall_mean": float(np.mean(recs))})
        rob[f"{kind}:{k}"] = rows
out["robustness"] = rob
fig, ax = plt.subplots(1, 2, figsize=(12, 4.3))
for a, (kind, title, xl) in zip(ax, [("noise", "Гауссів шум у числових ознаках", "Рівень шуму, частка σ ознаки"), ("flip", "Спотворення категорій", "Частка підмінених значень")]):
    for k in kinds:
        r = rob[f"{kind}:{k}"]
        a.errorbar([x["level"] for x in r], [x["auc_mean"] for x in r], yerr=[x["auc_std"] for x in r], marker="o", capsize=3, color=C.get(k, C["lr"]), label=names[k])
    a.set_xlabel(xl); a.set_ylabel("ROC-AUC на тесті (20 повторів)"); a.set_title(title); a.legend(fontsize=8)
savefig(fig, "exp-06-robustness")
# зсув розподілу: оцінка на зрізах, яких мало в навчанні
slices = {"усі": np.ones(len(te), bool), "сума > 75-го перцентиля": (te.credit_amount > df.credit_amount.quantile(.75)).values,
          "вік > 50": (te.age > 50).values, "строк > 36 міс.": (te.duration > 36).values}
shift = {}
for nm, msk in slices.items():
    if msk.sum() > 10 and 0 < y[msk].mean() < 1:
        shift[nm] = {"n": int(msk.sum()), **{k: float(roc_auc_score(y[msk], preds[k][msk])) for k in kinds}}
out["shift_slices"] = shift
print("зрізи:", json.dumps(shift, ensure_ascii=False))

# ---------------------------------------------------------------- Е7: залежність від обсягу навчальних даних
sizes = [100, 200, 300, 400, 500, 650, 800]
lc = {k: {s: [] for s in sizes} for k in kinds}
for s in sizes:
    for rep in range(5):
        sub = trva.sample(n=s, random_state=SEED + rep)
        if sub.bad.nunique() < 2: continue
        for k in kinds:
            feats_k = ["checking_status", "duration", "credit_amount"] if k == "baseline" else FEATURES
            pipe = make_pipe(k, {kk: (tuple(v) if isinstance(v, list) else v) for kk, v in best.get(k, {}).items()})
            pipe.fit(X_of(sub, feats_k), sub.bad)
            lc[k][s].append(float(roc_auc_score(y, pipe.predict_proba(X_of(te, feats_k))[:, 1])))
    print("обсяг", s, {k: round(float(np.mean(lc[k][s])), 3) for k in kinds}, flush=True)
out["learning_curve"] = {k: {str(s): v for s, v in d.items()} for k, d in lc.items()}
fig, ax = plt.subplots(figsize=(7.2, 4.4))
for k in kinds:
    m = np.array([np.mean(lc[k][s]) for s in sizes]); sd = np.array([np.std(lc[k][s]) for s in sizes])
    ax.plot(sizes, m, "o-", color=C.get(k, C["lr"]), label=names[k]); ax.fill_between(sizes, m - sd, m + sd, color=C.get(k, C["lr"]), alpha=0.15)
ax.set_xlabel("Розмір навчальної вибірки, записів"); ax.set_ylabel("ROC-AUC на тесті (5 випадкових підвибірок)")
ax.set_title("Чи допомогло б більше даних?"); ax.legend(fontsize=8)
savefig(fig, "exp-07-learning-curve")

# ---------------------------------------------------------------- дрейф даних (PSI)
def psi(a, b, bins=8):
    q = np.unique(np.quantile(a, np.linspace(0, 1, bins + 1)))
    q[0], q[-1] = -np.inf, np.inf
    pa = np.histogram(a, q)[0] / len(a) + 1e-4; pb = np.histogram(b, q)[0] / len(b) + 1e-4
    return float(np.sum((pb - pa) * np.log(pb / pa)))
ref = trva; new = df[df.credit_amount > df.credit_amount.quantile(.6)]  # імітація зсуву: нові заявки більші за суму
drift = {f: psi(ref[f].values, new[f].values) for f in NUM if f in FEATURES}
out["drift_psi"] = drift
fig, ax = plt.subplots(figsize=(7.4, 4))
ks = sorted(drift, key=drift.get)
ax.barh(ks, [drift[k] for k in ks], color=["#c23a3a" if drift[k] > 0.25 else "#d98a00" if drift[k] > 0.1 else "#1d8a4f" for k in ks])
ax.axvline(0.1, ls=":", color="gray"); ax.axvline(0.25, ls="--", color="#c23a3a")
ax.set_xlabel("PSI (індекс стабільності популяції); 0,1 — увага, 0,25 — дрейф"); ax.set_title("Виявлення дрейфу: нова партія заявок проти навчальних даних")
savefig(fig, "exp-08-drift")
alerts = [k for k, v in drift.items() if v > 0.25]
print("PSI:", {k: round(v, 3) for k, v in drift.items()}, "СПОВІЩЕННЯ про дрейф:", alerts)
out["drift_alerts"] = alerts
save("e5_e7_ml", out)
