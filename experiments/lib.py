"""Спільні засоби для експериментів ЛР 4: підключення до ланцюга, надсилання транзакцій із вимірюванням часу."""
import json
import os
import sys
import time

import requests
from eth_account import Account
from web3 import Web3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except Exception:
    pass
Account.enable_unaudited_hdwallet_features()
MNEMONIC = "test test test test test test test test test test test junk"
RESULTS = os.path.join(ROOT, "experiments", "results")
os.makedirs(RESULTS, exist_ok=True)
API = os.environ.get("API_URL", "http://127.0.0.1:8000")
GOOD = {"checking_status": "A14", "duration": 12, "credit_history": "A32", "purpose": "A43", "credit_amount": 1500, "savings": "A62",
        "employment": "A74", "installment_rate": 2, "other_debtors": "A101", "residence_since": 3, "property": "A121", "age": 41,
        "other_plans": "A143", "housing": "A152", "existing_credits": 1, "job": "A173", "num_dependents": 1, "telephone": "A192"}


class Ctx:
    def __init__(self, chain):
        self.chain = chain
        rpc = "http://127.0.0.1:8545" if chain == "localhost" else os.environ["SEPOLIA_RPC_URL"]
        self.w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 60}))
        dep = json.load(open(os.path.join(ROOT, "deployments", f"{chain}.json"), encoding="utf-8"))
        art = lambda n: json.load(open(os.path.join(ROOT, "artifacts", "contracts", f"{n}.sol", f"{n}.json"), encoding="utf-8"))["abi"]
        c = lambda n: self.w3.eth.contract(address=Web3.to_checksum_address(dep[n]), abi=art(n))
        self.book, self.registry, self.reputation = c("LoanBook"), c("ModelRegistry"), c("BorrowerReputation")
        self.dep = dep
        if chain == "localhost":
            acct = lambda i: Account.from_mnemonic(MNEMONIC, account_path=f"m/44'/60'/0'/0/{i}")
            self.admin, self.oracle, self.borrower, self.lender = acct(0), acct(1), acct(2), acct(3)
        else:
            k = lambda n: Account.from_key(os.environ[n])
            self.admin, self.oracle, self.borrower, self.lender = k("DEPLOYER_PRIVATE_KEY"), k("ORACLE_PRIVATE_KEY"), k("BORROWER_PRIVATE_KEY"), k("LENDER_PRIVATE_KEY")
        self.poll = 0.1 if chain == "localhost" else 0.5

    def tx(self, acct, fn, value=0, wait=True):
        """Підписує й надсилає виклик; повертає (receipt, секунд від відправлення до підтвердження)."""
        w3 = self.w3
        t = fn.build_transaction({"from": acct.address, "value": value, "nonce": w3.eth.get_transaction_count(acct.address, "pending"), "chainId": w3.eth.chain_id})
        signed = acct.sign_transaction(t)
        t0 = time.perf_counter()
        h = w3.eth.send_raw_transaction(signed.raw_transaction)
        if not wait:
            return h, 0.0
        rc = w3.eth.wait_for_transaction_receipt(h, timeout=300, poll_latency=self.poll)
        return rc, time.perf_counter() - t0

    def state(self, loan_id):
        return self.book.functions.getLoan(loan_id).call()[5]

    def wait_state_not(self, loan_id, state=1, timeout=300, poll=0.2):
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout:
            if self.state(loan_id) != state:
                return time.perf_counter() - t0
            time.sleep(poll)
        raise TimeoutError(f"позика {loan_id} лишилась у стані {state}")

    def increase_time(self, seconds):
        assert self.chain == "localhost"
        self.w3.provider.make_request("evm_increaseTime", [int(seconds)])
        self.w3.provider.make_request("evm_mine", [])


def post_application(app=None):
    r = requests.post(f"{API}/applications", json=app or GOOD, timeout=15)
    r.raise_for_status()
    return r.json()["hash"]


def save(name, obj):
    json.dump(obj, open(os.path.join(RESULTS, name + ".json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=float)
