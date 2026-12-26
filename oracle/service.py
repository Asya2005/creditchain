"""Сервіс-оракул CreditChain.
Слухає подію LoanRequested, бере анкету з API, перевіряє її хеш, викликає модель і надсилає в контракт
результат + версію моделі + хеш вхідних даних. Стійкий до збоїв: повторні спроби, ідемпотентність, журнал.
   python oracle/service.py            (змінні середовища див. .env.example та README)"""
import json
import logging
import os
import re
import sqlite3
import sys
import time

import requests
from web3 import Web3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
from common import FEATURES, add_derived, canonical, load_model, sha256_hex, validate_application  # noqa: E402

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except Exception:
    pass

LOG = logging.getLogger("oracle")


def setup_logging(path=None):
    path = path or os.environ.get("ORACLE_LOG") or os.path.join(ROOT, "oracle", "oracle.log")
    fmt = logging.Formatter('{"t":"%(asctime)s","lvl":"%(levelname)s","msg":%(message)s}')
    LOG.setLevel(logging.INFO)
    LOG.handlers.clear()
    for h in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(fmt)
        LOG.addHandler(h)


_KEYURL = re.compile(r"(https?://[^\s\"']+?/v\d/)[A-Za-z0-9_\-]{8,}")


def scrub(x):
    """Прибирає ключі API з адрес (RPC-постачальники кладуть ключ у URL) перед записом у журнал."""
    return _KEYURL.sub(r"\1***", str(x))


def jlog(level, event, **kw):
    kw = {k: (scrub(v) if isinstance(v, str) else v) for k, v in kw.items()}
    LOG.log(level, json.dumps({"event": event, **kw}, ensure_ascii=False, default=str))


def retry(fn, attempts=5, base=0.5, what="операція"):
    """Експоненційна затримка між спробами: 0.5, 1, 2, 4 с. Остання помилка піднімається вгору."""
    for i in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            jlog(logging.WARNING, "retry", what=what, attempt=i, error=str(e)[:200])
            if i == attempts:
                raise
            time.sleep(base * 2 ** (i - 1))


class State:
    """Стан оракула у SQLite: курсор блоків і журнал завдань. Завдяки йому перезапуск не дублює обробку."""

    def __init__(self, path):
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS cursor (chain TEXT PRIMARY KEY, last_block INTEGER);
        CREATE TABLE IF NOT EXISTS jobs (chain TEXT, loan_id INTEGER, status TEXT, tx_hash TEXT, note TEXT, updated REAL, PRIMARY KEY(chain, loan_id));""")

    def last_block(self, chain, default):
        r = self.con.execute("SELECT last_block FROM cursor WHERE chain=?", (chain,)).fetchone()
        return r[0] if r else default

    def set_block(self, chain, b):
        self.con.execute("INSERT OR REPLACE INTO cursor VALUES (?,?)", (chain, b))
        self.con.commit()

    def job(self, chain, loan_id):
        r = self.con.execute("SELECT status FROM jobs WHERE chain=? AND loan_id=?", (chain, loan_id)).fetchone()
        return r[0] if r else None

    def set_job(self, chain, loan_id, status, tx=None, note=None):
        self.con.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?)", (chain, loan_id, status, tx, note, time.time()))
        self.con.commit()


def model_input_hash(app: dict) -> str:
    """Хеш рівно того вектора ознак, що подається в модель (сирі + похідні ознаки, округлені до 6 знаків)."""
    import pandas as pd
    row = add_derived(pd.DataFrame([app])[FEATURES]).iloc[0].to_dict()
    row = {k: (round(float(v), 6) if isinstance(v, (int, float)) else v) for k, v in row.items()}
    return "0x" + sha256_hex(canonical(row))


class Oracle:
    def __init__(self, chain=None, rpc=None, version=None, api=None, state_path=None, key=None):
        self.chain = chain or os.environ.get("CHAIN", "localhost")
        self.rpc = rpc or os.environ.get("RPC_URL") or ("http://127.0.0.1:8545" if self.chain == "localhost" else os.environ.get("SEPOLIA_RPC_URL"))
        self.version_name = version or os.environ.get("MODEL_VERSION", "rf-v1")
        self.api = api or os.environ.get("API_URL", "http://127.0.0.1:8000")
        self.token = os.environ.get("ORACLE_API_TOKEN", "dev-oracle-token")
        self.w3 = Web3(Web3.HTTPProvider(self.rpc, request_kwargs={"timeout": 30}))
        key = key or os.environ.get("ORACLE_PRIVATE_KEY")
        if not key:
            raise SystemExit("Не задано ORACLE_PRIVATE_KEY (ключ оракула береться лише зі змінних середовища).")
        self.acct = self.w3.eth.account.from_key(key)
        dep = json.load(open(os.path.join(ROOT, "deployments", f"{self.chain}.json"), encoding="utf-8"))
        art = json.load(open(os.path.join(ROOT, "artifacts", "contracts", "LoanBook.sol", "LoanBook.json"), encoding="utf-8"))
        self.book = self.w3.eth.contract(address=Web3.to_checksum_address(dep["LoanBook"]), abi=art["abi"])
        self.deployed_at = dep.get("deployedAtBlock", 0)
        self.version_id = Web3.keccak(text=self.version_name)
        self.state = State(state_path or os.environ.get("ORACLE_STATE") or os.path.join(ROOT, "oracle", "state.sqlite"))
        self.model = load_model(self.version_name)
        self.fail_submit = int(os.environ.get("FAIL_SUBMIT_FIRST_N", "0"))  # для експериментів: імітація збоїв мережі

    # ---------------------------------------------------------------- допоміжне
    def _get_app(self, h):
        def call():
            r = requests.get(f"{self.api}/applications/{h}", headers={"X-Api-Token": self.token}, timeout=10)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        return retry(call, what="GET application")

    def _post_decision(self, loan_id, body):
        def call():
            r = requests.post(f"{self.api}/decisions/{loan_id}", json={"chain": self.chain, **body}, headers={"X-Api-Token": self.token}, timeout=10)
            r.raise_for_status()
        try:
            retry(call, attempts=3, what="POST decision")
        except Exception as e:  # noqa: BLE001
            jlog(logging.ERROR, "decision_not_saved", loan_id=loan_id, error=str(e)[:200])

    def _submit(self, loan_id, pd_bps, input_hash):
        state = {"n": 0}

        def call():
            if self.fail_submit > 0:
                self.fail_submit -= 1
                raise ConnectionError("імітований збій мережі")
            tx = self.book.functions.submitScore(loan_id, pd_bps, self.version_id, bytes.fromhex(input_hash[2:])).build_transaction({
                "from": self.acct.address, "nonce": self.w3.eth.get_transaction_count(self.acct.address, "pending"), "chainId": self.w3.eth.chain_id})
            signed = self.acct.sign_transaction(tx)
            h = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            rc = self.w3.eth.wait_for_transaction_receipt(h, timeout=180)
            if rc.status != 1:
                raise RuntimeError("транзакція відкотилась")
            return rc
        return retry(call, attempts=5, what="submitScore")

    # ---------------------------------------------------------------- обробка однієї заявки
    def handle(self, loan_id: int, features_hash: str) -> str:
        if self.state.job(self.chain, loan_id) in ("done", "anomalous", "integrity_failed", "skipped"):
            return "already"
        loan = self.book.functions.getLoan(loan_id).call()
        if loan[5] != 1:  # state != Requested: хтось уже оцінив або позичальник скасував
            self.state.set_job(self.chain, loan_id, "skipped", note=f"state={loan[5]}")
            jlog(logging.INFO, "skipped", loan_id=loan_id, state=loan[5])
            return "skipped"
        T = {"t0": time.time()}
        app = self._get_app(features_hash)
        T["api_get"] = time.time()
        if app is None:
            self.state.set_job(self.chain, loan_id, "no_data", note="анкету видалено або не знайдено")
            jlog(logging.WARNING, "no_data", loan_id=loan_id)
            return "no_data"
        if "0x" + sha256_hex(canonical(app)) != features_hash.lower():
            self.state.set_job(self.chain, loan_id, "integrity_failed")
            self._post_decision(loan_id, {"pd_bps": 0, "model_version": self.version_name, "input_hash": "0x", "status": "integrity_failed",
                                          "note": "хеш анкети не збігається з записаним у ланцюгу; рішення не ухвалюється"})
            jlog(logging.ERROR, "integrity_failed", loan_id=loan_id, expected=features_hash)
            return "integrity_failed"
        problems = validate_application(app)
        if problems:
            self.state.set_job(self.chain, loan_id, "anomalous", note="; ".join(problems))
            self._post_decision(loan_id, {"pd_bps": 0, "model_version": self.version_name, "input_hash": "0x", "status": "anomalous",
                                          "note": "аномальні вхідні дані: " + "; ".join(problems)})
            jlog(logging.WARNING, "anomalous_input", loan_id=loan_id, problems=problems)
            return "anomalous"
        pd_, factors = self.model.explain(app, top=5)
        pd_bps = int(round(pd_ * 10000))
        input_hash = model_input_hash(app)
        T["model"] = time.time()
        t0 = time.time()
        rc = self._submit(loan_id, pd_bps, input_hash)
        T["chain"] = time.time()
        txh = rc.transactionHash.hex()
        txh = txh if txh.startswith("0x") else "0x" + txh
        self.state.set_job(self.chain, loan_id, "done", tx=txh)
        self._post_decision(loan_id, {"pd_bps": pd_bps, "model_version": self.version_name, "input_hash": input_hash, "tx_hash": txh,
                                      "factors": factors, "status": "scored"})
        T["post"] = time.time()
        jlog(logging.INFO, "scored", loan_id=loan_id, pd_bps=pd_bps, version=self.version_name, tx=txh, confirm_s=round(time.time() - t0, 2),
             api_get_s=round(T["api_get"] - T["t0"], 4), model_s=round(T["model"] - T["api_get"], 4),
             chain_s=round(T["chain"] - T["model"], 4), post_s=round(T["post"] - T["chain"], 4))
        return "scored"

    # ---------------------------------------------------------------- головний цикл
    def run_once(self) -> int:
        latest = self.w3.eth.block_number
        start = self.state.last_block(self.chain, self.deployed_at - 1) + 1
        if start > latest:
            return 0
        step = int(os.environ.get("LOG_CHUNK", "10" if self.chain != "localhost" else "5000"))  # безкоштовні RPC обмежують діапазон getLogs
        logs = []
        for lo in range(start, latest + 1, step):
            hi = min(lo + step - 1, latest)
            logs += retry(lambda lo=lo, hi=hi: self.book.events.LoanRequested.get_logs(from_block=lo, to_block=hi), what="get_logs")
        n = 0
        for ev in logs:
            self.handle(int(ev["args"]["id"]), "0x" + ev["args"]["featuresHash"].hex())
            n += 1
        self.state.set_block(self.chain, latest)
        return n

    def run_forever(self, poll=2.0):
        jlog(logging.INFO, "start", chain=self.chain, oracle=self.acct.address, version=self.version_name)
        while True:
            try:
                self.run_once()
            except Exception as e:  # noqa: BLE001
                jlog(logging.ERROR, "loop_error", error=str(e)[:300])
            time.sleep(poll)


if __name__ == "__main__":
    setup_logging()
    Oracle().run_forever(float(os.environ.get("POLL_SECONDS", "2")))
