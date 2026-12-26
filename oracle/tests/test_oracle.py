import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
os.environ.setdefault("CREDITCHAIN_DB", os.path.join(tempfile.mkdtemp(), "t.sqlite"))
import service  # noqa: E402

APP = {"checking_status": "A12", "duration": 24, "credit_history": "A32", "purpose": "A43", "credit_amount": 3000, "savings": "A61",
       "employment": "A73", "installment_rate": 3, "other_debtors": "A101", "residence_since": 2, "property": "A121", "age": 35,
       "other_plans": "A143", "housing": "A152", "existing_credits": 1, "job": "A173", "num_dependents": 1, "telephone": "A191"}


def test_retry_succeeds_after_failures(monkeypatch):
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("x")
        return "ok"
    assert service.retry(flaky, attempts=5) == "ok" and calls["n"] == 3


def test_retry_gives_up_and_raises(monkeypatch):
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    with pytest.raises(ConnectionError):
        service.retry(lambda: (_ for _ in ()).throw(ConnectionError("down")), attempts=3)


def test_state_is_persistent_and_idempotent(tmp_path):
    p = str(tmp_path / "s.sqlite")
    s = service.State(p)
    assert s.job("localhost", 1) is None
    s.set_job("localhost", 1, "done", tx="0xabc")
    s.set_block("localhost", 77)
    s2 = service.State(p)  # «перезапуск»
    assert s2.job("localhost", 1) == "done" and s2.last_block("localhost", 0) == 77


def test_input_hash_is_stable_and_sensitive():
    a = service.model_input_hash(APP)
    assert a == service.model_input_hash(dict(reversed(list(APP.items()))))
    assert a != service.model_input_hash({**APP, "duration": 25})
    assert a.startswith("0x") and len(a) == 66


def test_model_returns_probability_and_factors():
    from common import load_model
    m = load_model("rf-v1")
    pd_, factors = m.explain(APP, top=5)
    assert 0 < pd_ < 1 and len(factors) == 5 and {"feature", "effect_pp", "value"} <= set(factors[0])


def test_riskier_application_gets_higher_pd():
    from common import load_model
    import pandas as pd
    m = load_model("rf-v1")
    risky = {**APP, "checking_status": "A11", "duration": 48, "credit_amount": 9000, "savings": "A61"}
    safe = {**APP, "checking_status": "A14", "duration": 10, "credit_amount": 1200, "savings": "A64"}
    assert m.predict_pd(pd.DataFrame([risky]))[0] > m.predict_pd(pd.DataFrame([safe]))[0]


def test_batched_explain_equals_slow_version():
    """Оптимізація (пакетний виклик моделі) не змінює результат пояснення."""
    from common import load_model
    m = load_model("rf-v1")
    a, fa = m.explain(APP, top=18)
    b, fb = m.explain_slow(APP, top=18)
    assert abs(a - b) < 1e-9
    assert {f["feature"]: f["effect_pp"] for f in fa} == {f["feature"]: f["effect_pp"] for f in fb}
