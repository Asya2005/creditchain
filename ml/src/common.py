"""Спільний код ML-частини: завантаження даних, ознаки, обгортка моделі з калібруванням і поясненням.
Усе детерміноване: початкове значення генератора SEED = 42."""
import hashlib
import json
import os
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "german.data")
MODELS = os.path.join(ROOT, "models")

COLUMNS = ["checking_status", "duration", "credit_history", "purpose", "credit_amount", "savings", "employment",
           "installment_rate", "personal_status", "other_debtors", "residence_since", "property", "age",
           "other_plans", "housing", "existing_credits", "job", "num_dependents", "telephone", "foreign_worker"]
NUM = ["duration", "credit_amount", "installment_rate", "residence_since", "age", "existing_credits", "num_dependents"]
CAT_ALL = [c for c in COLUMNS if c not in NUM]
# Ознаки, які НЕ подаємо в модель: стать/сімейний стан і статус іноземного працівника (етика та антидискримінаційні норми).
EXCLUDED = ["personal_status", "foreign_worker"]
CAT = [c for c in CAT_ALL if c not in EXCLUDED]
# Похідні ознаки, що будуються в конвеєрі.
DERIVED = ["monthly_payment", "log_amount"]
FEATURES = [c for c in COLUMNS if c not in EXCLUDED]  # сирі ознаки заявки (18)
BASELINE_FEATURES = ["checking_status", "duration", "credit_amount"]


def load_raw() -> pd.DataFrame:
    """Завантажує UCI Statlog German Credit. Ціль: bad = 1 (ризик дефолту), 0 = добрий клієнт."""
    df = pd.read_csv(RAW, sep=" ", header=None, names=COLUMNS + ["target"])
    df["bad"] = (df["target"] == 2).astype(int)
    return df.drop(columns="target")


def add_derived(X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    X["monthly_payment"] = X["credit_amount"] / X["duration"]
    X["log_amount"] = np.log1p(X["credit_amount"])
    return X


def canonical(obj: dict) -> str:
    """Канонічний JSON (відсортовані ключі, без пробілів): основа для хешування анкети."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(s: str | bytes) -> str:
    b = s.encode("utf-8") if isinstance(s, str) else s
    return hashlib.sha256(b).hexdigest()


def preprocessor(scale: bool, features=None) -> ColumnTransformer:
    """Предобробка: one-hot для категорій; для нейромережі додатково стандартизація чисел."""
    num = [c for c in (features or FEATURES) if c in NUM] + DERIVED
    cat = [c for c in (features or FEATURES) if c in CAT_ALL]
    num_tr = StandardScaler() if scale else "passthrough"
    return ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat), ("num", num_tr, num)])


def feature_names_after(pre: ColumnTransformer) -> list[str]:
    return list(pre.get_feature_names_out())


class CalibratedModel:
    """Модель + калібрування Платта (виправляє ймовірності) + пояснення рішення методом occlusion.
    predict_pd повертає ймовірність дефолту; explain – внесок кожної ознаки у зміну ймовірності."""

    def __init__(self, pipeline: Pipeline, calibrator: LogisticRegression, background: pd.DataFrame, features: list[str]):
        self.pipeline = pipeline
        self.calibrator = calibrator
        self.features = features
        self.background = background  # навчальні дані для «середнього» значення ознаки
        self.medians = background[features].median(numeric_only=True).to_dict()
        self.modes = background[features].mode().iloc[0].to_dict()

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        return self.pipeline.predict_proba(add_derived(X[self.features]))[:, 1]

    def predict_pd(self, X: pd.DataFrame) -> np.ndarray:
        p = np.clip(self._raw(X), 1e-4, 1 - 1e-4)
        z = np.log(p / (1 - p)).reshape(-1, 1)
        return self.calibrator.predict_proba(z)[:, 1]

    def explain(self, row: dict, top: int = 5):
        """Для кожної ознаки: на скільки зміниться ймовірність дефолту, якщо замінити її «типовим» значенням.
        Усі варіанти (1 + кількість ознак) передаються в модель ОДНИМ пакетом: так у ~15 разів швидше, ніж по одному."""
        X = pd.DataFrame([row])[self.features]
        variants = [X]
        for f in self.features:
            Z = X.copy()
            Z[f] = self.medians[f] if f in NUM else self.modes[f]
            variants.append(Z)
        P = self.predict_pd(pd.concat(variants, ignore_index=True))
        base = float(P[0])
        out = [{"feature": f, "value": row[f], "effect_pp": round((base - float(P[i + 1])) * 100, 2)} for i, f in enumerate(self.features)]
        out.sort(key=lambda d: -abs(d["effect_pp"]))
        return base, out[:top]

    def explain_slow(self, row: dict, top: int = 5):
        """Початкова версія (до оптимізації): окремий виклик моделі для кожної ознаки. Лишена для експерименту «до/після»."""
        X = pd.DataFrame([row])[self.features]
        base = float(self.predict_pd(X)[0])
        out = []
        for f in self.features:
            Z = X.copy()
            Z[f] = self.medians[f] if f in NUM else self.modes[f]
            out.append({"feature": f, "value": row[f], "effect_pp": round((base - float(self.predict_pd(Z)[0])) * 100, 2)})
        out.sort(key=lambda d: -abs(d["effect_pp"]))
        return base, out[:top]


def save_model(obj, name: str) -> dict:
    os.makedirs(MODELS, exist_ok=True)
    path = os.path.join(MODELS, f"{name}.joblib")
    joblib.dump(obj, path, compress=3)
    raw = open(path, "rb").read()
    return {"path": path, "sha256": sha256_hex(raw), "size_kb": round(len(raw) / 1024, 1)}


def load_model(name: str) -> CalibratedModel:
    return joblib.load(os.path.join(MODELS, f"{name}.joblib"))


class Timer:
    def __enter__(self):
        self.t = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.s = time.perf_counter() - self.t


# ---------------------------------------------------------------- перевірка вхідних даних заявки
def _allowed():
    df = load_raw()
    return {c: sorted(df[c].unique().tolist()) for c in CAT_ALL}


ALLOWED = _allowed()
HARD_RANGE = {"duration": (1, 72), "credit_amount": (100, 60000), "installment_rate": (1, 4), "residence_since": (1, 4),
              "age": (18, 100), "existing_credits": (0, 10), "num_dependents": (0, 10)}


def validate_application(app: dict) -> list[str]:
    """Повертає список проблем. Порожній список означає, що анкета придатна для моделі.
    Аномальні значення (поза фізичними межами або незнайомі коди) модель не оцінює."""
    errs = []
    for f in FEATURES:
        if f not in app:
            errs.append(f"немає поля {f}")
            continue
        v = app[f]
        if f in NUM:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                errs.append(f"{f}: потрібне число")
            else:
                lo, hi = HARD_RANGE[f]
                if not (lo <= v <= hi):
                    errs.append(f"{f}={v} поза допустимими межами {lo}–{hi}")
        elif v not in ALLOWED[f]:
            errs.append(f"{f}: невідомий код {v!r}")
    extra = set(app) - set(FEATURES)
    if extra:
        errs.append("зайві поля: " + ", ".join(sorted(extra)))
    return errs
