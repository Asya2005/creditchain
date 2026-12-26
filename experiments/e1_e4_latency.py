"""Е1 + Е4: затримка підтвердження операцій і час повного сценарію з розкладом по компонентах.
   python experiments/e1_e4_latency.py localhost 10     |     python experiments/e1_e4_latency.py sepolia 6
Потрібні: нода (для localhost), API, оракул (CHAIN відповідає мережі)."""
import sys
import time

from lib import Ctx, GOOD, post_application, save, requests, API
from web3 import Web3

chain, N = sys.argv[1], int(sys.argv[2])
c = Ctx(chain)
E = Web3.to_wei
ops = {k: [] for k in ["requestLoan", "fund", "withdraw (позичальник)", "repay", "withdraw (кредитор)"]}
gas = {k: [] for k in ops}
scen = []
for i in range(N):
    app = {**GOOD, "credit_amount": 1400 + 7 * i + (3 if chain == "sepolia" else 0)}  # різні анкети → різні хеші
    t_start = time.perf_counter()
    t = time.perf_counter(); h = post_application(app); t_api = time.perf_counter() - t
    rc, s_req = c.tx(c.borrower, c.book.functions.requestLoan(E(0.0003, "ether"), 30, bytes.fromhex(h[2:])))
    g = {"requestLoan": rc.gasUsed}
    loan_id = c.book.functions.loanCount().call()
    t_pick = time.perf_counter()
    c.wait_state_not(loan_id, 1, poll=0.1 if chain == "localhost" else 0.5)
    s_oracle = time.perf_counter() - t_pick   # від підтвердження заявки до схвалення (оракул: API + модель + транзакція)
    assert c.state(loan_id) == 2, "позику не схвалено"
    dd = requests.get(f"{API}/decisions/{loan_id}", params={"chain": chain}).json()
    g["submitScore (оракул)"] = c.w3.eth.get_transaction_receipt(dd["tx_hash"]).gasUsed if dd.get("tx_hash") else None
    rc, s_fund = c.tx(c.lender, c.book.functions.fund(loan_id), value=E(0.0003, "ether")); g["fund"] = rc.gasUsed
    rc, s_wb = c.tx(c.borrower, c.book.functions.withdraw()); g["withdraw (позичальник)"] = rc.gasUsed
    due = c.book.functions.repayAmountOf(loan_id).call()
    rc, s_rep = c.tx(c.borrower, c.book.functions.repay(loan_id), value=due); g["repay"] = rc.gasUsed
    rc, s_wl = c.tx(c.lender, c.book.functions.withdraw()); g["withdraw (кредитор)"] = rc.gasUsed
    total = time.perf_counter() - t_start
    for k, v in zip(ops, [s_req, s_fund, s_wb, s_rep, s_wl]):
        ops[k].append(v)
    for k, v in g.items():
        gas.setdefault(k, []).append(v)
    d = requests.get(f"{API}/decisions/{loan_id}", params={"chain": chain}).json()
    scen.append({"loan_id": loan_id, "api_save_s": t_api, "request_tx_s": s_req, "oracle_pipeline_s": s_oracle, "fund_s": s_fund,
                 "withdraw_b_s": s_wb, "repay_s": s_rep, "withdraw_l_s": s_wl, "total_s": total, "pd_bps": d.get("pd_bps")})
    print(f"{chain} #{i+1}/{N}: всього {total:.1f} с (заявка {s_req:.2f}, оракул {s_oracle:.2f}, фінансування {s_fund:.2f}, повернення {s_rep:.2f})", flush=True)
    time.sleep(0.2)
save(f"e1_e4_{chain}", {"ops": ops, "gas": gas, "scenarios": scen, "N": N})
