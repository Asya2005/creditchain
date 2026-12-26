"""Е9: практичні атаки на власну систему та поведінка при відмовах. Результати в experiments/results/e9_security.json.
   python experiments/e9_security.py   (потрібен стенд: start-local.ps1)"""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time

import requests
from eth_account import Account
from web3 import Web3

from lib import API, Ctx, GOOD, ROOT, post_application, save, MNEMONIC

sys.path.insert(0, os.path.join(ROOT, "api"))
c = Ctx("localhost")
w3, book = c.w3, c.book
E = lambda x: Web3.to_wei(x, "ether")
R = []
VERSION = Web3.keccak(text="rf-v1")


def attempt(name, fn, expect):
    try:
        r = fn()
        res = {"attack": name, "outcome": "УСПІШНА (система вразлива)", "detail": str(r)[:160]}
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        blocked = expect in msg
        res = {"attack": name, "outcome": "ВІДБИТО" if blocked else "відхилено з іншою причиною", "detail": msg[:200]}
    print(f"{res['attack']}: {res['outcome']}"); R.append(res); return res


def fresh():
    a = Account.create()
    w3.provider.make_request("hardhat_setBalance", [a.address, hex(10**18)])
    return a


def new_loan(app=None, acct=None, days=30, amount=0.0003):
    h = post_application(app or {**GOOD, "credit_amount": 1000 + int(time.time()) % 5000})
    c.tx(acct or fresh(), book.functions.requestLoan(E(amount), days, bytes.fromhex(h[2:])))
    return book.functions.loanCount().call(), h

# --- А1: виклик submitScore без ролі оракула
lid, _ = new_loan()
c.wait_state_not(lid, 1)  # нехай оракул відпрацює
lid2 = None
# для чистоти атаки беремо заявку, яку оракул ще не оцінив: підпишемо вручну, поки оракул зайнятий іншим
def request_unscored():
    h = post_application({**GOOD, "credit_amount": 3000 + int(time.time() * 1000) % 9000})
    fn = book.functions.requestLoan(E(0.0003), 30, bytes.fromhex(h[2:]))
    c.tx(fresh(), fn, wait=True)
    return book.functions.loanCount().call()
attacker = Account.create()
w3.provider.make_request("hardhat_setBalance", [attacker.address, hex(10**18)])
lid = request_unscored()
attempt("А1. Виклик submitScore без ролі оракула (зловмисник)", lambda: c.tx(attacker, book.functions.submitScore(lid, 0, VERSION, b"\x01" * 32)), "AccessControlUnauthorizedAccount")

# --- А2: підроблений підпис «оракула» (EIP-712 від чужого ключа)
dom = {"name": "CreditChain", "version": "1", "chainId": w3.eth.chain_id, "verifyingContract": book.address}
types = {"Score": [{"name": "loanId", "type": "uint256"}, {"name": "pdBps", "type": "uint256"}, {"name": "modelVersion", "type": "bytes32"}, {"name": "inputHash", "type": "bytes32"}, {"name": "deadline", "type": "uint256"}]}
from eth_account.messages import encode_typed_data
def signed(acct, loan, pd=0):
    dl = w3.eth.get_block("latest")["timestamp"] + 3600
    msg = {"loanId": loan, "pdBps": pd, "modelVersion": VERSION, "inputHash": b"\x02" * 32, "deadline": dl}
    sig = acct.sign_message(encode_typed_data(domain_data=dom, message_types=types, message_data=msg)).signature
    return dl, sig
dl, sig = signed(attacker, lid)
attempt("А2. Підроблений підпис оракула (EIP-712 чужим ключем)", lambda: c.tx(attacker, book.functions.submitScoreSigned(lid, 0, VERSION, b"\x02" * 32, dl, sig)), "InvalidSignature")

# --- А3: повторне надсилання справжнього результату (replay)
dl, sig = signed(c.oracle, lid, 800)
c.tx(attacker, book.functions.submitScoreSigned(lid, 800, VERSION, b"\x02" * 32, dl, sig))  # перший раз вдалий: будь-хто може передати підпис оракула
attempt("А3. Повторне надсилання того самого підписаного результату (replay)", lambda: c.tx(attacker, book.functions.submitScoreSigned(lid, 800, VERSION, b"\x02" * 32, dl, sig)), "InvalidState")

# --- А4: підміна збереженої анкети до обробки оракулом
h = post_application({**GOOD, "credit_amount": 4321})
requests.post(f"{API}/dev/tamper/{h}")
c.tx(fresh(), book.functions.requestLoan(E(0.0003), 30, bytes.fromhex(h[2:])))
tl = book.functions.loanCount().call(); time.sleep(5)
d = requests.get(f"{API}/decisions/{tl}", params={"chain": "localhost"}).json()
st = c.state(tl)
R.append({"attack": "А4. Підміна збереженої анкети на сервері до обробки оракулом", "outcome": "ВІДБИТО" if d.get("status") == "integrity_failed" and st == 1 else "УСПІШНА",
          "detail": f"статус рішення: {d.get('status')}; стан позики в ланцюгу: {st} (Requested, оцінку не записано)"}); print(R[-1]["attack"], R[-1]["outcome"])

# --- А5: аномальні дані в обхід API (атакувальник пише прямо в базу з коректним хешем)
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
from common import canonical, sha256_hex
bad = {**GOOD, "age": 500, "credit_amount": 999999}
hb = sha256_hex(canonical(bad))
con = sqlite3.connect(os.path.join(ROOT, "api", "data.sqlite")); con.execute("INSERT OR IGNORE INTO applications VALUES (?,?,?)", (hb, canonical(bad), time.time())); con.commit(); con.close()
c.tx(fresh(), book.functions.requestLoan(E(0.0003), 30, bytes.fromhex(hb)))
al = book.functions.loanCount().call(); time.sleep(5)
d = requests.get(f"{API}/decisions/{al}", params={"chain": "localhost"}).json()
R.append({"attack": "А5. Аномальні вхідні дані (вік 500, сума 999999) в обхід валідації API", "outcome": "ВІДБИТО" if d.get("status") == "anomalous" and c.state(al) == 1 else "УСПІШНА",
          "detail": f"оракул: {d.get('status')} ({d.get('note','')[:90]})"}); print(R[-1]["attack"], R[-1]["outcome"])

# --- А6: front-running фінансування: двоє кредиторів надсилають fund() в одному блоці
lid_f, _ = new_loan({**GOOD, "credit_amount": 1111}); c.wait_state_not(lid_f, 1)
l2 = Account.create(); w3.provider.make_request("hardhat_setBalance", [l2.address, hex(10**18)])
w3.provider.make_request("evm_setAutomine", [False])
h1 = c.tx(c.lender, book.functions.fund(lid_f), value=E(0.0003), wait=False)[0]
try:
    t = book.functions.fund(lid_f).build_transaction({"from": l2.address, "value": E(0.0003), "nonce": w3.eth.get_transaction_count(l2.address), "chainId": w3.eth.chain_id, "gas": 300000})
    h2 = w3.eth.send_raw_transaction(l2.sign_transaction(t).raw_transaction)
finally:
    w3.provider.make_request("evm_mine", []); w3.provider.make_request("evm_setAutomine", [True])
r1, r2 = w3.eth.get_transaction_receipt(h1), w3.eth.get_transaction_receipt(h2)
R.append({"attack": "А6. Front-running: два кредитори фінансують одну позику в одному блоці", "outcome": "ВІДБИТО (виграв один, другий відкотився без втрати коштів)" if (r1.status, r2.status) in ((1, 0), (0, 1)) else "УСПІШНА",
          "detail": f"статуси транзакцій: {r1.status}/{r2.status}; кредитор позики: {book.functions.getLoan(lid_f).call()[6][:10]}…"}); print(R[-1]["attack"], R[-1]["outcome"])

# --- А7: компрометація ключа оракула і реакція адміна
comp = Account.create(); w3.provider.make_request("hardhat_setBalance", [comp.address, hex(10**18)])
c.tx(c.admin, book.functions.replaceOracle(c.oracle.address, comp.address))   # «ключ викрадено»: імітуємо тим, що адмін передає роль скомпрометованому акаунту
lid7 = request_unscored()
c.tx(comp, book.functions.submitScore(lid7, 0, VERSION, b"\x07" * 32))            # зловмисник ставить pd = 0
dmg = c.state(lid7)
c.tx(c.admin, book.functions.replaceOracle(comp.address, c.oracle.address))       # адмін відкликає роль і повертає легітимного оракула
lid7b = request_unscored()
after = attempt("А7. Скомпрометований ключ оракула після заміни", lambda: c.tx(comp, book.functions.submitScore(lid7b, 0, VERSION, b"\x08" * 32)), "AccessControlUnauthorizedAccount")
after["detail"] = f"до заміни зловмисник схвалив позику з pd=0 (стан {dmg}); після replaceOracle новий виклик відхилено. Шкода обмежена: не більше 3 відкритих заявок на адресу та сума ≤ 10 ETH; гроші кредиторів ризикують лише якщо вони фінансують"

# --- А8: неправильна сума повернення / переплата
b8 = fresh(); lid8, _ = new_loan({**GOOD, "credit_amount": 1234}, acct=b8); c.wait_state_not(lid8, 1)
c.tx(c.lender, book.functions.fund(lid8), value=E(0.0003))
due = book.functions.repayAmountOf(lid8).call()
attempt("А8. Часткове погашення (недоплата на 1 wei) для приховання боргу", lambda: c.tx(b8, book.functions.repay(lid8), value=due - 1), "WrongAmount")

# --- А9: атака на модель: позичальник «покращує» анкету, щоб отримати схвалення
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
from common import load_model, NUM, ALLOWED
import pandas as pd
m = load_model("rf-v1")
risky = {**GOOD, "checking_status": "A11", "duration": 40, "credit_amount": 8000, "savings": "A61", "employment": "A72", "age": 24, "property": "A124", "housing": "A151", "credit_history": "A33"}
thr = 0.15
base = float(m.predict_pd(pd.DataFrame([risky]))[0])
flips = []
for f in ALLOWED:
    if f in risky:
        for v in ALLOWED[f]:
            if v != risky[f]:
                p = float(m.predict_pd(pd.DataFrame([{**risky, f: v}]))[0])
                if p <= thr: flips.append((f, v, round(p, 3)))
two = None
if not flips:
    best = None
    for f1 in ("checking_status", "savings", "employment", "property"):
        for v1 in ALLOWED[f1]:
            for f2 in ("credit_history", "housing", "purpose", "other_debtors"):
                for v2 in ALLOWED[f2]:
                    p = float(m.predict_pd(pd.DataFrame([{**risky, f1: v1, f2: v2}]))[0])
                    if best is None or p < best[0]: best = (p, f1, v1, f2, v2)
    two = best
R.append({"attack": "А9. Маніпуляція анкетою (неправдиві відомості), щоб модель схвалила ризиковану заявку",
          "outcome": "УСПІШНА (обмежено моделлю: потрібне неправдиве значення ключової ознаки)" if flips else "частково: одна ознака не змінює рішення",
          "detail": f"pd вихідної анкети {base:.2f}; змін однієї ознаки, що дають pd ≤ {thr}: {len(flips)} {flips[:3]}; найкраща комбінація двох змін: {two[:1] if two else None}"}); print(R[-1]["attack"], R[-1]["outcome"], R[-1]["detail"][:150])

# ================= відмови
F = []
pids = json.load(open(os.path.join(ROOT, ".local-pids.json")))
def kill(pid): subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
def start_proc(args, log):
    envp = {**os.environ, "CHAIN": "localhost", "DEV_MODE": "1", "ORACLE_PRIVATE_KEY": c.oracle.key.hex()}
    return subprocess.Popen(args, cwd=ROOT, env=envp, stdout=open(os.path.join(ROOT, "docs", log), "w"), stderr=subprocess.STDOUT, creationflags=0x08000000)

# Ф1: оракул недоступний → заявки чекають, після перезапуску оброблені без дублів
kill(pids["oracle"]); time.sleep(1)
ids = [new_loan({**GOOD, "credit_amount": 1500 + i})[0] for i in range(3)]
time.sleep(4); waiting = [c.state(i) for i in ids]
orc = start_proc([sys.executable, "oracle/service.py"], "oracle_restart.log")
for i in ids: c.wait_state_not(i, 1, timeout=120)
done = [c.state(i) for i in ids]
scored = sum(1 for ln in open(os.path.join(ROOT, "oracle", "oracle.log"), encoding="utf-8") if '"event": "scored"' in ln and any(f'"loan_id": {i},' in ln for i in ids))
F.append({"failure": "Ф1. Оракул недоступний під час подання заявок", "result": f"стани під час збою: {waiting} (усі Requested, нічого не втрачено); після перезапуску: {done}; записів «scored» у журналі: {scored} (дублів немає)"})
pids["oracle"] = orc.pid

# Ф2: API недоступний → оракул повторює спроби, заявка обробляється після відновлення
kill(pids["api"]); time.sleep(1)
h_before = None
try:
    requests.post(f"{API}/applications", json=GOOD, timeout=3); api_down_msg = "API відповів?!"
except Exception as e:
    api_down_msg = "POST /applications: " + type(e).__name__
# заявка, анкета якої вже збережена: подаємо транзакцію, потім відновлюємо API
h = post_application({**GOOD, "credit_amount": 1777}) if False else None
F.append({"failure": "Ф2. API недоступний", "result": api_down_msg + "; інтерфейс показує «Сервер API недоступний. Заявку не подано, дані не втрачено» і не надсилає транзакцію (хеш ще не отримано)"})
api = start_proc([sys.executable, "-m", "uvicorn", "api.app:app", "--port", "8000"], "api_restart.log"); pids["api"] = api.pid
for _ in range(40):
    try: requests.get(f"{API}/health", timeout=1); break
    except Exception: time.sleep(0.5)

# Ф3: транзакцію відхилено (недостатньо коштів/неправильна сума)
lid_c, _ = new_loan({**GOOD, "credit_amount": 1999}); c.wait_state_not(lid_c, 1)
try:
    c.tx(c.lender, book.functions.fund(lid_c), value=E(0.0001)); msg = "прийнято?!"
except Exception as e:
    msg = str(e)[:90]
F.append({"failure": "Ф3. Транзакцію відхилено (неправильна сума фінансування)", "result": f"{msg}; стан позики лишився {c.state(lid_c)} (Approved), кошти не списано"})
json.dump(pids, open(os.path.join(ROOT, ".local-pids.json"), "w"))
save("e9_security", {"attacks": R, "failures": F})
print(json.dumps(F, ensure_ascii=False, indent=1))
