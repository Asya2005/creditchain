"""Серверний API (FastAPI): те, чого немає в ланцюгу: анкети, пояснення рішень, картки моделей.
   uvicorn api.app:app --port 8000        Документація OpenAPI: http://127.0.0.1:8000/docs"""
import json
import os
import sys

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
sys.path.insert(0, ROOT)
from api import db  # noqa: E402
from common import FEATURES, canonical, sha256_hex, validate_application  # noqa: E402

app = FastAPI(title="CreditChain API", version="1.0",
              description="Позаланцюгове сховище анкет, пояснень рішень моделі й карток моделей. У блокчейні зберігаються лише хеші.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

CON = db.connect()
ORACLE_TOKEN = lambda: os.environ.get("ORACLE_API_TOKEN", "dev-oracle-token")  # у production задається змінною середовища


def require_oracle(x_api_token: str | None = Header(default=None)):
    if x_api_token != ORACLE_TOKEN():
        raise HTTPException(status_code=401, detail="потрібен токен оракула (заголовок X-Api-Token)")


class Decision(BaseModel):
    chain: str = "localhost"
    pd_bps: int
    model_version: str
    input_hash: str
    tx_hash: str | None = None
    factors: list[dict] = []
    status: str = "scored"
    note: str | None = None


@app.get("/health", summary="Стан сервісу")
def health():
    return {"status": "ok", "features": len(FEATURES)}


@app.post("/applications", summary="Зберегти анкету, повернути її SHA-256", status_code=201)
def post_application(application: dict):
    problems = validate_application(application)
    if problems:
        raise HTTPException(status_code=422, detail=problems)
    return {"hash": "0x" + db.put_application(CON, application)}


@app.get("/applications/{h}", summary="Прочитати анкету (лише оракул)", dependencies=[Depends(require_oracle)])
def get_application(h: str):
    a = db.get_application(CON, h.removeprefix("0x"))
    if a is None:
        raise HTTPException(status_code=404, detail="анкету не знайдено (можливо, видалено на вимогу суб'єкта даних)")
    return a


@app.get("/verify/{h}", summary="Перевірка цілісності: перерахувати хеш збереженої анкети")
def verify(h: str):
    h = h.removeprefix("0x")
    recomputed = db.verify_application(CON, h)
    if recomputed is None:
        raise HTTPException(status_code=404, detail="анкету не знайдено")
    return {"expected": "0x" + h, "recomputed": "0x" + recomputed, "match": recomputed == h}


class VerifyBody(BaseModel):
    application: dict
    expected_hash: str


@app.post("/verify", summary="Перевірити довільну анкету проти хешу з ланцюга")
def verify_body(body: VerifyBody):
    r = sha256_hex(canonical(body.application))
    return {"expected": body.expected_hash, "recomputed": "0x" + r, "match": "0x" + r == body.expected_hash.lower()}


@app.delete("/applications/{h}", summary="Видалити анкету (право на забуття); хеш у ланцюгу лишається", dependencies=[Depends(require_oracle)])
def delete_application(h: str):
    if not db.delete_application(CON, h.removeprefix("0x")):
        raise HTTPException(status_code=404, detail="анкету не знайдено")
    return {"deleted": True}


@app.post("/decisions/{loan_id}", summary="Зберегти пояснення рішення (оракул)", dependencies=[Depends(require_oracle)], status_code=201)
def post_decision(loan_id: int, d: Decision):
    db.put_decision(CON, loan_id, d.chain, d.model_dump())
    return {"saved": True}


@app.get("/decisions/{loan_id}", summary="Пояснення рішення моделі: ймовірність, чинники, версія, транзакція")
def get_decision(loan_id: int, chain: str = "localhost"):
    d = db.get_decision(CON, loan_id, chain)
    if d is None:
        raise HTTPException(status_code=404, detail="рішення ще немає")
    return d


@app.get("/models", summary="Метрики навчених моделей")
def models():
    p = os.path.join(ROOT, "ml", "reports", "metrics.json")
    if not os.path.exists(p):
        raise HTTPException(status_code=404, detail="метрики відсутні: запустіть ml/src/train.py")
    m = json.load(open(p, encoding="utf-8"))
    return {k: {kk: vv for kk, vv in v.items() if kk in ("roc_auc", "pr_auc", "f1", "recall", "precision", "threshold", "sha256", "size_kb")}
            for k, v in m["results"].items()}


@app.get("/models/{version}/card", summary="Картка моделі (markdown)")
def model_card(version: str):
    if not version.replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="некоректна версія")
    p = os.path.join(ROOT, "ml", "model_cards", f"{version}.md")
    if not os.path.exists(p):
        raise HTTPException(status_code=404, detail="картки немає")
    return {"version": version, "markdown": open(p, encoding="utf-8").read()}


@app.post("/dev/tamper/{h}", summary="[лише DEV_MODE=1] підмінити збережену анкету для демонстрації перевірки цілісності")
def tamper(h: str):
    if os.environ.get("DEV_MODE") != "1":
        raise HTTPException(status_code=403, detail="вимкнено")
    h = h.removeprefix("0x")
    a = db.get_application(CON, h)
    if a is None:
        raise HTTPException(status_code=404, detail="анкету не знайдено")
    a["credit_amount"] = int(a["credit_amount"]) + 1
    CON.execute("UPDATE applications SET body=? WHERE hash=?", (canonical(a), h))
    CON.commit()
    return {"tampered": True}
