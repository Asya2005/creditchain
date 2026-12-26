"""Навчання, підбір гіперпараметрів, оцінювання, графіки, картки моделей.
   python ml/src/train.py     (відтворюваний запуск однією командою; SEED = 42)"""
import itertools
import json
import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import shap
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score, roc_curve, precision_recall_curve)
from sklearn.model_selection import RepeatedStratifiedKFold, cross_val_score, learning_curve, train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

from common import (BASELINE_FEATURES, CalibratedModel, FEATURES, MODELS, ROOT, SEED, NUM, Timer, add_derived,
                    feature_names_after, load_raw, preprocessor, save_model, sha256_hex)
from plots import C, save

np.random.seed(SEED)
COST_FN, COST_FP = 5, 1  # офіційна матриця витрат набору: пропустити поганого у 5 разів дорожче


def split(df):
    tr, rest = train_test_split(df, test_size=0.4, stratify=df["bad"], random_state=SEED)
    va, te = train_test_split(rest, test_size=0.5, stratify=rest["bad"], random_state=SEED)
    return tr.reset_index(drop=True), va.reset_index(drop=True), te.reset_index(drop=True)


def X_of(d, feats=FEATURES):
    return add_derived(d[feats])


def make_pipe(kind, params=None, feats=FEATURES):
    p = params or {}
    if kind == "baseline":
        pre = preprocessor(True, BASELINE_FEATURES)
        return Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=1000, random_state=SEED))])
    if kind == "lr":
        return Pipeline([("pre", preprocessor(True)), ("clf", LogisticRegression(max_iter=2000, C=p.get("C", 0.3), random_state=SEED))])
    if kind == "rf":
        return Pipeline([("pre", preprocessor(False)), ("clf", RandomForestClassifier(
            n_estimators=p.get("n_estimators", 300), max_depth=p.get("max_depth", 8), min_samples_leaf=p.get("min_samples_leaf", 3),
            class_weight="balanced", random_state=SEED, n_jobs=-1))])
    if kind == "mlp":
        return Pipeline([("pre", preprocessor(True)), ("clf", MLPClassifier(
            hidden_layer_sizes=p.get("hidden", (64,)), alpha=p.get("alpha", 1e-2), learning_rate_init=p.get("lr", 1e-3),
            max_iter=800, random_state=SEED))])
    raise ValueError(kind)


def fit(kind, params, d, feats=None):
    feats = BASELINE_FEATURES if kind == "baseline" else FEATURES
    pipe = make_pipe(kind, params)
    with Timer() as t:
        pipe.fit(X_of(d, feats), d["bad"])
    return pipe, t.s


def platt(pipe, dva, feats):
    p = np.clip(pipe.predict_proba(X_of(dva, feats))[:, 1], 1e-4, 1 - 1e-4)
    cal = LogisticRegression(C=1e6, max_iter=1000).fit(np.log(p / (1 - p)).reshape(-1, 1), dva["bad"])
    return cal


def cost_at(y, pd_, t):
    pred_bad = pd_ > t
    fn = ((~pred_bad) & (y == 1)).sum()
    fp = (pred_bad & (y == 0)).sum()
    return COST_FN * fn + COST_FP * fp


def best_threshold(y, pd_):
    grid = np.linspace(0.05, 0.95, 91)
    costs = [cost_at(y, pd_, t) for t in grid]
    return float(grid[int(np.argmin(costs))])


def metrics(y, pd_, t):
    pb = (pd_ > t).astype(int)
    return {"roc_auc": roc_auc_score(y, pd_), "pr_auc": average_precision_score(y, pd_), "f1": f1_score(y, pb),
            "precision": precision_score(y, pb), "recall": recall_score(y, pb), "brier": brier_score_loss(y, pd_),
            "cost": int(cost_at(y, pd_, t)), "threshold": t}


def boot_ci(y, pd_, n=1000):
    rng = np.random.default_rng(SEED)
    vals = []
    y = np.asarray(y)
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        vals.append(roc_auc_score(y[i], pd_[i]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def main():
    df = load_raw()
    tr, va, te = split(df)
    print(f"розбиття: train {len(tr)}, valid {len(va)}, test {len(te)}; частка дефолтів {tr.bad.mean():.3f}/{va.bad.mean():.3f}/{te.bad.mean():.3f}")
    summary = {"seed": SEED, "split": {"train": len(tr), "valid": len(va), "test": len(te)}}

    # ---------------- підбір гіперпараметрів на валідаційній вибірці
    grids = {
        "rf": [dict(zip(("n_estimators", "max_depth", "min_samples_leaf"), v)) for v in itertools.product([100, 300], [4, 8, None], [1, 3, 5])],
        "mlp": [dict(zip(("hidden", "alpha", "lr"), v)) for v in itertools.product([(32,), (64,), (64, 32)], [1e-3, 1e-2, 1e-1], [1e-3, 1e-2])],
        "lr": [{"C": c} for c in (0.03, 0.1, 0.3, 1.0, 3.0)],
    }
    tuning, best = {}, {}
    for kind, grid in grids.items():
        rows = []
        for p in grid:
            pipe, ts = fit(kind, p, tr)
            pv = pipe.predict_proba(X_of(va))[:, 1]
            rows.append({**{k: (str(v) if k == "hidden" else v) for k, v in p.items()},
                         "val_auc": roc_auc_score(va.bad, pv), "val_pr_auc": average_precision_score(va.bad, pv), "train_s": ts})
        t = pd.DataFrame(rows)
        t["max_depth"] = t["max_depth"].astype(object) if "max_depth" in t else None
        tuning[kind] = t
        bi = int(t["val_auc"].idxmax())
        best[kind] = grid[bi]
        print(f"{kind}: перебрано {len(grid)}; найкраще {best[kind]} AUC(valid)={t.val_auc.max():.4f}")
        t.to_csv(os.path.join(ROOT, "reports", f"tuning_{kind}.csv"), index=False) if os.path.isdir(os.path.join(ROOT, "reports")) else None
    summary["best_params"] = {k: {kk: (list(vv) if isinstance(vv, tuple) else vv) for kk, vv in v.items()} for k, v in best.items()}

    # ---------------- фінальне навчання на train, калібрування й поріг на valid, оцінка на test
    kinds = ["baseline", "lr", "rf", "mlp"]
    names = {"baseline": "Базовий метод (LR, 3 ознаки)", "lr": "Логістична регресія (18 ознак)", "rf": "Random Forest", "mlp": "Нейромережа MLP"}
    models, res, preds = {}, {}, {}
    for k in kinds:
        feats = BASELINE_FEATURES if k == "baseline" else FEATURES
        pipe, ts = fit(k, best.get(k), tr)
        cal = platt(pipe, va, feats)
        cm = CalibratedModel(pipe, cal, tr, feats)
        pv = cm.predict_pd(va)
        thr = best_threshold(va.bad.values, pv)
        with Timer() as tp:
            pt = cm.predict_pd(te)
        m = metrics(te.bad.values, pt, thr)
        m["ci95_auc"] = boot_ci(te.bad.values, pt)
        m["train_s"] = ts
        m["predict_ms_per_1"] = tp.s / len(te) * 1000
        info = save_model(cm, f"{k}-v1")
        m["size_kb"], m["sha256"] = info["size_kb"], info["sha256"]
        models[k], res[k], preds[k] = cm, m, pt
        print(f"{k}: test AUC {m['roc_auc']:.3f} PR-AUC {m['pr_auc']:.3f} F1 {m['f1']:.3f} cost {m['cost']} thr {thr:.2f}")
    # ---------------- повторна крос-валідація (розкид по фолдах) на train+valid
    trva = pd.concat([tr, va]).reset_index(drop=True)
    rskf = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=SEED)
    cv = {}
    for k in kinds:
        feats = BASELINE_FEATURES if k == "baseline" else FEATURES
        pipe = make_pipe(k, best.get(k))
        cv[k] = cross_val_score(pipe, X_of(trva, feats), trva.bad, cv=rskf, scoring="roc_auc").tolist()
        res[k]["cv_auc_mean"], res[k]["cv_auc_std"] = float(np.mean(cv[k])), float(np.std(cv[k]))
        print(f"{k}: CV AUC {np.mean(cv[k]):.3f} ± {np.std(cv[k]):.3f}")
    json.dump(cv, open(os.path.join(ROOT, "reports", "cv_scores.json"), "w"))
    summary["results"] = res
    json.dump(summary, open(os.path.join(ROOT, "reports", "metrics.json"), "w"), indent=2, default=float)
    tuning_out = {k: v.to_dict(orient="records") for k, v in tuning.items()}
    json.dump(tuning_out, open(os.path.join(ROOT, "reports", "tuning.json"), "w"), indent=2, default=str)
    np.save(os.path.join(ROOT, "reports", "test_pred.npy"), np.array([preds[k] for k in kinds]))

    # ================================================================ ГРАФІКИ
    y = te.bad.values
    # 1. Криві навчання: функція втрат MLP по епохах + якість залежно від обсягу вибірки
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    mlp_clf = models["mlp"].pipeline.named_steps["clf"]
    ax[0].plot(mlp_clf.loss_curve_, color=C["mlp"])
    ax[0].set_xlabel("Епоха навчання"); ax[0].set_ylabel("Функція втрат (log-loss) на навчальній вибірці")
    ax[0].set_title("Крива втрат нейромережі MLP")
    for k in ("rf", "mlp"):
        sizes, trs, vas = learning_curve(make_pipe(k, best[k]), X_of(trva), trva.bad, cv=5, scoring="roc_auc",
                                         train_sizes=np.linspace(0.2, 1.0, 6), random_state=SEED, shuffle=True)
        ax[1].plot(sizes, vas.mean(1), "o-", color=C[k], label=f"{names[k]}: перевірка")
        ax[1].fill_between(sizes, vas.mean(1) - vas.std(1), vas.mean(1) + vas.std(1), color=C[k], alpha=0.15)
        ax[1].plot(sizes, trs.mean(1), "--", color=C[k], alpha=0.5, label=f"{names[k]}: навчання")
    ax[1].set_xlabel("Розмір навчальної вибірки, записів"); ax[1].set_ylabel("ROC-AUC"); ax[1].legend(fontsize=8)
    ax[1].set_title("Залежність якості від обсягу даних (5-fold)")
    save(fig, "ml-01-learning-curves")

    # 2. Матриці помилок
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.9))
    for a, k in zip(ax, ["baseline", "rf", "mlp"]):
        thr = res[k]["threshold"]
        cmx = confusion_matrix(y, (preds[k] > thr).astype(int))
        a.imshow(cmx, cmap="Blues")
        for (i, j), v in np.ndenumerate(cmx):
            a.text(j, i, v, ha="center", va="center", fontsize=14, color="white" if v > cmx.max() / 2 else "black")
        a.set_xticks([0, 1], ["Схвалено", "Відхилено"]); a.set_yticks([0, 1], ["Добрий", "Дефолт"])
        a.set_xlabel("Рішення моделі"); a.set_ylabel("Фактично"); a.set_title(f"{names[k]}\nпоріг {thr:.2f}", fontsize=10); a.grid(False)
    save(fig, "ml-02-confusion")

    # 3. ROC і PR
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
    for k in kinds:
        f, t_, _ = roc_curve(y, preds[k]); ax[0].plot(f, t_, color=C.get(k, C["lr"]), label=f"{names[k]} (AUC {res[k]['roc_auc']:.3f})")
        p, r, _ = precision_recall_curve(y, preds[k]); ax[1].plot(r, p, color=C.get(k, C["lr"]), label=f"{names[k]} (AP {res[k]['pr_auc']:.3f})")
    ax[0].plot([0, 1], [0, 1], ":", color="gray"); ax[0].set_xlabel("Частка хибних тривог (FPR)"); ax[0].set_ylabel("Частка виявлених дефолтів (TPR)")
    ax[0].set_title("ROC-крива, тестова вибірка"); ax[0].legend(fontsize=8)
    ax[1].axhline(y.mean(), ls=":", color="gray"); ax[1].set_xlabel("Повнота (recall)"); ax[1].set_ylabel("Точність (precision)")
    ax[1].set_title("PR-крива, тестова вибірка (пунктир: частка дефолтів)"); ax[1].legend(fontsize=8)
    save(fig, "ml-03-roc-pr")

    # 4. Важливість ознак: перестановкова + SHAP (RF)
    rf = models["rf"]
    Xte = X_of(te)
    pi = permutation_importance(rf.pipeline, Xte, te.bad, scoring="roc_auc", n_repeats=15, random_state=SEED)
    order = np.argsort(pi.importances_mean)[::-1][:12]
    cols = list(Xte.columns)
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.barh([cols[i] for i in order][::-1], pi.importances_mean[order][::-1], xerr=pi.importances_std[order][::-1], color=C["rf"])
    ax.set_xlabel("Падіння ROC-AUC після перемішування ознаки"); ax.set_title("Важливість ознак (Random Forest, перестановка)")
    save(fig, "ml-04-importance-permutation")
    pre = rf.pipeline.named_steps["pre"]; clf = rf.pipeline.named_steps["clf"]
    Xt = pre.transform(Xte)
    sv = shap.TreeExplainer(clf).shap_values(Xt)
    sv = sv[..., 1] if getattr(sv, "ndim", 2) == 3 else sv[1] if isinstance(sv, list) else sv
    fn = feature_names_after(pre)
    grouped = {}
    for j, n in enumerate(fn):
        orig = n.split("__", 1)[1]
        for c in cols:
            if orig == c or orig.startswith(c + "_"):
                orig = c; break
        grouped.setdefault(orig, np.zeros(len(Xte)))
        grouped[orig] += sv[:, j]
    mean_abs = {k: float(np.abs(v).mean()) for k, v in grouped.items()}
    top = sorted(mean_abs.items(), key=lambda x: -x[1])[:12]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.barh([a for a, _ in top][::-1], [b for _, b in top][::-1], color="#7a4bd6")
    ax.set_xlabel("Середній |внесок SHAP| у ймовірність дефолту"); ax.set_title("Значення SHAP за ознаками (Random Forest, тест)")
    save(fig, "ml-05-importance-shap")
    summary["shap_top"] = top

    # 5. Порівняння моделей з розкидом
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    xs = np.arange(len(kinds))
    ax.bar(xs - 0.2, [res[k]["roc_auc"] for k in kinds], 0.38, color=[C.get(k, C["lr"]) for k in kinds], label="ROC-AUC (тест)",
           yerr=[[res[k]["roc_auc"] - res[k]["ci95_auc"][0] for k in kinds], [res[k]["ci95_auc"][1] - res[k]["roc_auc"] for k in kinds]], capsize=4)
    ax.bar(xs + 0.2, [res[k]["cv_auc_mean"] for k in kinds], 0.38, color=[C.get(k, C["lr"]) for k in kinds], alpha=0.5, hatch="//",
           label="ROC-AUC (CV 5×3, середнє ± σ)", yerr=[res[k]["cv_auc_std"] for k in kinds], capsize=4)
    ax.set_xticks(xs, [names[k].replace(" (", "\n(") for k in kinds], fontsize=8); ax.set_ylim(0.5, 0.9)
    ax.set_ylabel("ROC-AUC"); ax.set_title("Порівняння моделей: тест (95 % ДІ) і крос-валідація"); ax.legend(fontsize=8)
    save(fig, "ml-06-compare")

    # 6. Вплив гіперпараметрів
    t = tuning["rf"].copy(); t["max_depth"] = t["max_depth"].astype(str)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    for ne, g in t.groupby("n_estimators"):
        s = g.groupby("max_depth")["val_auc"].max().reindex(["4", "8", "None"]); ax[0].plot(s.index, s.values, "o-", label=f"{ne} дерев")
    ax[0].set_xlabel("Максимальна глибина дерева"); ax[0].set_ylabel("ROC-AUC на валідації (найкраще за min_samples_leaf)")
    ax[0].set_title("Random Forest: вплив глибини"); ax[0].legend()
    t2 = tuning["mlp"]
    for h, g in t2.groupby("hidden"):
        s = g.groupby("alpha")["val_auc"].max(); ax[1].semilogx(s.index, s.values, "o-", label=f"шари {h}")
    ax[1].set_xlabel("Сила L2-регуляризації alpha"); ax[1].set_ylabel("ROC-AUC на валідації (найкраще за швидкістю навчання)")
    ax[1].set_title("MLP: вплив регуляризації"); ax[1].legend(fontsize=8)
    save(fig, "ml-07-hyperparams")

    # 7-8. Аналіз помилок: за сумою, за строком; 9. калібрування
    best_k = "rf"
    pb = (preds[best_k] > res[best_k]["threshold"]).astype(int)
    err = (pb != y)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    q = pd.qcut(te["credit_amount"], 5)
    g = pd.DataFrame({"q": q, "err": err, "fn": (pb == 0) & (y == 1), "fp": (pb == 1) & (y == 0)}).groupby("q", observed=True).mean()
    xl = [f"{int(i.left)}–{int(i.right)}" for i in g.index]
    ax[0].bar(xl, g["fn"] * 100, color=C["bad"], label="Пропущений дефолт (FN)")
    ax[0].bar(xl, g["fp"] * 100, bottom=g["fn"] * 100, color=C["lr"], label="Хибна відмова (FP)")
    ax[0].set_xlabel("Сума кредиту, DM (квінтилі)"); ax[0].set_ylabel("Частка помилкових рішень, %"); ax[0].set_title("Помилки RF за сумою кредиту"); ax[0].legend(fontsize=8)
    ax[0].tick_params(axis="x", labelsize=8)
    bins = pd.cut(te["duration"], [0, 12, 24, 36, 80])
    g2 = pd.DataFrame({"b": bins, "fn": (pb == 0) & (y == 1), "fp": (pb == 1) & (y == 0)}).groupby("b", observed=True).mean()
    xl2 = ["до 12", "13–24", "25–36", "понад 36"]
    ax[1].bar(xl2, g2["fn"] * 100, color=C["bad"], label="Пропущений дефолт (FN)")
    ax[1].bar(xl2, g2["fp"] * 100, bottom=g2["fn"] * 100, color=C["lr"], label="Хибна відмова (FP)")
    ax[1].set_xlabel("Строк кредиту, місяців"); ax[1].set_ylabel("Частка помилкових рішень, %"); ax[1].set_title("Помилки RF за строком"); ax[1].legend(fontsize=8)
    save(fig, "ml-08-errors")
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    for k in ("rf", "mlp"):
        fr, mp = calibration_curve(y, preds[k], n_bins=6, strategy="quantile"); ax.plot(mp, fr, "o-", color=C[k], label=names[k])
    ax.plot([0, 1], [0, 1], ":", color="gray"); ax.set_xlabel("Передбачена ймовірність дефолту"); ax.set_ylabel("Фактична частка дефолтів")
    ax.set_title("Калібрування ймовірностей (після Platt)"); ax.legend(fontsize=8)
    save(fig, "ml-09-calibration")
    err_rows = te.assign(pd_rf=preds["rf"], pred_bad=pb, err=err)
    summary["error_amount_quintiles"] = {str(k): float(v) for k, v in g["err"].items()}
    json.dump(summary, open(os.path.join(ROOT, "reports", "metrics.json"), "w"), indent=2, default=float)

    # ================================================================ КАРТКИ МОДЕЛЕЙ І ПАЛІТРА РЕЄСТРУ
    reg = {}
    for k, ver in (("rf", "rf-v1"), ("mlp", "mlp-v1")):
        m = res[k]
        card = f"""# Картка моделі {ver}

**Призначення:** оцінка ймовірності дефолту (прострочення) позики за анкетою позичальника; результат (pd) подається в контракт LoanBook.
**Не призначена для:** реальних кредитних рішень, оцінки юридичних осіб, країн/періодів поза навчальною вибіркою.

## Дані
UCI Statlog (German Credit), 1000 записів, 18 ознак анкети (без статі/сімейного стану та статусу іноземного працівника), частка дефолтів 30 %.
Розбиття (стратифіковане, SEED=42): навчання {len(tr)}, валідація {len(va)}, тест {len(te)}.

## Модель
{names[k]}; гіперпараметри: {json.dumps(summary['best_params'][k], ensure_ascii=False)}. Ймовірності калібровані (Platt) на валідаційній вибірці.
Поріг схвалення: pd ≤ {m['threshold']:.2f} (мінімізує витрати 5·FN + 1·FP на валідації).

## Метрики на тесті
ROC-AUC {m['roc_auc']:.3f} (95 % ДІ {m['ci95_auc'][0]:.3f}–{m['ci95_auc'][1]:.3f}); PR-AUC {m['pr_auc']:.3f}; F1 {m['f1']:.3f};
precision {m['precision']:.3f}; recall {m['recall']:.3f}; Brier {m['brier']:.3f}; крос-валідація AUC {m['cv_auc_mean']:.3f} ± {m['cv_auc_std']:.3f}.

## Обмеження
Мала вибірка (1000), дані 1990-х років (Німеччина), немає часової структури, перевірка на дрейф не проводилась; імовірності придатні лише для навчальної демонстрації.
Хеш SHA-256 файлу моделі: {m['sha256']}.
"""
        os.makedirs(os.path.join(ROOT, "model_cards"), exist_ok=True)
        cp = os.path.join(ROOT, "model_cards", f"{ver}.md")
        open(cp, "w", encoding="utf-8").write(card)
        reg[ver] = {"versionId_name": ver, "modelHash": "0x" + m["sha256"], "cardHash": "0x" + sha256_hex(card.encode("utf-8")),
                    "thresholdBps": int(round(m["threshold"] * 10000)), "name": ver}
    json.dump(reg, open(os.path.join(MODELS, "registry.json"), "w"), indent=2)
    print("Готово. Версії для реєстру:", json.dumps(reg, indent=1)[:400])


if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    main()
