import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ["CREDITCHAIN_DB"] = os.path.join(tempfile.mkdtemp(), "t.sqlite")
os.environ["DEV_MODE"] = "1"
os.environ["ORACLE_API_TOKEN"] = "t0ken"
from fastapi.testclient import TestClient  # noqa: E402

from api.app import app  # noqa: E402

client = TestClient(app)
H = {"X-Api-Token": "t0ken"}
GOOD = {"checking_status": "A12", "duration": 24, "credit_history": "A32", "purpose": "A43", "credit_amount": 3000, "savings": "A61",
        "employment": "A73", "installment_rate": 3, "other_debtors": "A101", "residence_since": 2, "property": "A121", "age": 35,
        "other_plans": "A143", "housing": "A152", "existing_credits": 1, "job": "A173", "num_dependents": 1, "telephone": "A191"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_openapi_documented():
    r = client.get("/openapi.json")
    paths = r.json()["paths"]
    assert "/applications" in paths and "/verify/{h}" in paths and "/decisions/{loan_id}" in paths


def test_save_application_returns_sha256():
    r = client.post("/applications", json=GOOD)
    assert r.status_code == 201
    assert r.json()["hash"].startswith("0x") and len(r.json()["hash"]) == 66


def test_hash_is_deterministic_regardless_of_key_order():
    a = client.post("/applications", json=GOOD).json()["hash"]
    b = client.post("/applications", json=dict(reversed(list(GOOD.items())))).json()["hash"]
    assert a == b


def test_rejects_anomalous_application():
    bad = {**GOOD, "age": 200}
    r = client.post("/applications", json=bad)
    assert r.status_code == 422 and any("age" in p for p in r.json()["detail"])


def test_rejects_unknown_code_and_missing_field():
    assert client.post("/applications", json={**GOOD, "purpose": "ZZZ"}).status_code == 422
    short = dict(GOOD); short.pop("duration")
    assert client.post("/applications", json=short).status_code == 422


def test_rejects_extra_fields():
    assert client.post("/applications", json={**GOOD, "personal_status": "A93"}).status_code == 422


def test_read_application_requires_oracle_token():
    h = client.post("/applications", json=GOOD).json()["hash"]
    assert client.get(f"/applications/{h}").status_code == 401
    assert client.get(f"/applications/{h}", headers={"X-Api-Token": "wrong"}).status_code == 401
    r = client.get(f"/applications/{h}", headers=H)
    assert r.status_code == 200 and r.json()["age"] == 35


def test_verify_ok_then_tampered():
    h = client.post("/applications", json=GOOD).json()["hash"]
    assert client.get(f"/verify/{h}").json()["match"] is True
    assert client.post(f"/dev/tamper/{h}").status_code == 200
    v = client.get(f"/verify/{h}").json()
    assert v["match"] is False and v["recomputed"] != v["expected"]


def test_verify_body_detects_substitution():
    h = client.post("/applications", json=GOOD).json()["hash"]
    assert client.post("/verify", json={"application": GOOD, "expected_hash": h}).json()["match"] is True
    assert client.post("/verify", json={"application": {**GOOD, "credit_amount": 1}, "expected_hash": h}).json()["match"] is False


def test_verify_unknown_hash_404():
    assert client.get("/verify/0x" + "00" * 32).status_code == 404


def test_delete_application_right_to_erasure():
    h = client.post("/applications", json={**GOOD, "age": 41}).json()["hash"]
    assert client.delete(f"/applications/{h}").status_code == 401
    assert client.delete(f"/applications/{h}", headers=H).status_code == 200
    assert client.get(f"/applications/{h}", headers=H).status_code == 404
    assert client.delete(f"/applications/{h}", headers=H).status_code == 404


def test_decision_roundtrip_and_auth():
    body = {"chain": "localhost", "pd_bps": 1234, "model_version": "rf-v1", "input_hash": "0x" + "ab" * 32, "factors": [{"feature": "duration", "effect_pp": 3.2}]}
    assert client.post("/decisions/7", json=body).status_code == 401
    assert client.post("/decisions/7", json=body, headers=H).status_code == 201
    r = client.get("/decisions/7", params={"chain": "localhost"})
    assert r.status_code == 200 and r.json()["pd_bps"] == 1234
    assert client.get("/decisions/999").status_code == 404


def test_models_and_card():
    r = client.get("/models")
    assert r.status_code == 200 and "rf" in r.json()
    c = client.get("/models/rf-v1/card")
    assert c.status_code == 200 and "Картка моделі" in c.json()["markdown"]
    assert client.get("/models/nope/card").status_code == 404
    assert client.get("/models/..%2Fx/card").status_code in (400, 404)


def test_concurrent_saves_do_not_fail():
    """Регресія: під навантаженням (ЛР 4, Е3) спільне з'єднання SQLite давало 500; тепер звернення серіалізуються."""
    from concurrent.futures import ThreadPoolExecutor
    def post(i):
        return client.post("/applications", json={**GOOD, "credit_amount": 1000 + i}).status_code
    with ThreadPoolExecutor(max_workers=16) as ex:
        codes = list(ex.map(post, range(60)))
    assert set(codes) == {201}
