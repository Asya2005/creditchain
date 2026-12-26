"""Графіки ЛР 2 (газ) і ЛР 4 (експерименти) з сирих результатів experiments/results/*.json та docs/gas-*.json."""
import json
import os
import sys
import statistics as st

import numpy as np
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ml", "src"))
from plots import C, save
R = lambda n: json.load(open(os.path.join(ROOT, "experiments", "results", n + ".json"), encoding="utf-8"))
G = lambda n: json.load(open(os.path.join(ROOT, "docs", n + ".json"), encoding="utf-8"))
BLUE, GREEN, ORANGE, RED, GRAY = "#3556d8", "#1d8a4f", "#d98a00", "#c23a3a", "#8a8f98"

# ---------------------------------------------------------------- ЛР 2: газ по функціях до/після
b, a = G("gas-before"), G("gas-after")
keys = [k for k in b if not k.startswith("deploy") and not k.startswith("СЦЕНАРІЙ") and k != "registerVersion"]
fig, ax = plt.subplots(figsize=(11, 4.8))
x = np.arange(len(keys))
ax.bar(x - 0.2, [b[k] for k in keys], 0.4, color=GRAY, label="До оптимізацій (v1)")
ax.bar(x + 0.2, [a[k] for k in keys], 0.4, color=GREEN, label="Після (v2)")
for i, k in enumerate(keys):
    ax.text(i + 0.2, a[k] + 3000, f"{a[k]//1000}k", ha="center", fontsize=7)
ax.set_xticks(x, [k.replace(" (", "\n(") for k in keys], fontsize=7.5)
ax.set_ylabel("Газ, одиниць"); ax.set_title("Газ функцій LoanBook до і після оптимізацій (локальна мережа, evm cancun)"); ax.legend()
save(fig, "gas-chart")
# етапи оптимізації
st_keys = ["requestLoan (перша заявка адреси)", "submitScore (схвалення)", "fund", "repay", "СЦЕНАРІЙ: головний сценарій повністю"]
stages = [("v1", b), ("+ упаковка struct", G("gas-opt1")), ("+ без збереженої суми повернення", G("gas-opt2")), ("+ кеш читань, unchecked, 1 виклик реєстру", G("gas-opt3"))]
fig, ax = plt.subplots(figsize=(11, 4.3))
for i, (nm, d) in enumerate(stages):
    ax.bar(np.arange(len(st_keys)) + (i - 1.5) * 0.2, [d[k] for k in st_keys], 0.2, label=nm, color=[GRAY, BLUE, ORANGE, GREEN][i])
ax.set_xticks(range(len(st_keys)), [k.replace("СЦЕНАРІЙ: ", "").replace(" (", "\n(") for k in st_keys], fontsize=8)
ax.set_ylabel("Газ, одиниць"); ax.set_title("Внесок кожної оптимізації"); ax.legend(fontsize=8)
save(fig, "gas-stages")

# ---------------------------------------------------------------- Е1: затримка
loc, sep = R("e1_e4_localhost"), R("e1_e4_sepolia")
ops = list(loc["ops"])
fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4))
ax[0].boxplot([loc["ops"][k] for k in ops], tick_labels=[o.replace(" (", "\n(") for o in ops], showmeans=True)
ax[0].set_yscale("log"); ax[0].set_ylabel("Час від відправлення до підтвердження, с (лог. шкала)"); ax[0].set_title(f"Локальна мережа Hardhat (n = {loc['N']})")
ax[1].boxplot([sep["ops"][k] for k in ops], tick_labels=[o.replace(" (", "\n(") for o in ops], showmeans=True)
ax[1].set_ylabel("Час від відправлення до підтвердження, с"); ax[1].set_title(f"Sepolia (n = {sep['N']})"); ax[1].set_ylim(0, 16)
for a_ in ax: a_.tick_params(axis="x", labelsize=7.5)
save(fig, "exp-01-latency")

# ---------------------------------------------------------------- Е2: масштабування газу
e2 = R("e2_gas_scaling")
fig, ax = plt.subplots(1, 3, figsize=(14, 4))
for key, a_, ttl, xl in [("requestLoan_vs_records", ax[0], "requestLoan і submitScore від кількості позик", "Кількість позик у контракті"),]:
    xs = sorted(map(int, e2[key])); a_.plot(xs, [st.mean(e2[key][str(x)]) for x in xs], "o-", color=BLUE, label="requestLoan")
    a_.plot(xs, [st.mean(e2["submitScore_vs_records"][str(x)]) for x in xs], "s-", color=GREEN, label="submitScore")
    a_.set_xlabel(xl); a_.set_ylabel("Газ"); a_.set_title(ttl, fontsize=10); a_.legend(); a_.set_ylim(0, 200000)
xs = sorted(map(int, e2["registerVersion_vs_name_len"])); ys = [st.mean(e2["registerVersion_vs_name_len"][str(x)]) for x in xs]
ax[1].plot(xs, ys, "o-", color=ORANGE); ax[1].set_xlabel("Довжина назви версії, байт"); ax[1].set_ylabel("Газ"); ax[1].set_title("registerVersion: лінійне зростання", fontsize=10)
sl = np.polyfit(xs, ys, 1)[0]; ax[1].text(20, max(ys) * 0.9, f"≈ {sl:.0f} газу / байт", color=ORANGE)
xs = sorted(map(int, e2["getLoans_view_gas_vs_page"])); ys = [st.mean(e2["getLoans_view_gas_vs_page"][str(x)]) for x in xs]
ax[2].plot(xs, ys, "o-", color=RED); ax[2].set_xlabel("Розмір сторінки getLoans, записів"); ax[2].set_ylabel("Газ виклику (view)"); ax[2].set_title("Читання сторінки: лінійне", fontsize=10)
sl2 = np.polyfit(xs, ys, 1)[0]; ax[2].text(5, max(ys) * 0.85, f"≈ {sl2:.0f} газу / запис", color=RED)
save(fig, "exp-02-gas-scaling")

# ---------------------------------------------------------------- Е3: навантаження до/після
bef = R("e3_load_before_10_50") + R("e3_load_before100"); aft = R("e3_load_after")
levels = sorted({r["users"] for r in aft})
def agg(rs, k): return [(np.mean([r[k] for r in rs if r["users"] == n]), np.std([r[k] for r in rs if r["users"] == n])) for n in levels]
fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
for nm, rs, c in (("до оптимізації пояснення", bef, GRAY), ("після (пакетний виклик моделі)", aft, GREEN)):
    m = agg(rs, "throughput_per_s"); ax[0].errorbar(levels, [x[0] for x in m], yerr=[x[1] for x in m], marker="o", capsize=3, color=c, label=nm)
    m = agg(rs, "lat_p50_s"); ax[1].errorbar(levels, [x[0] for x in m], yerr=[x[1] for x in m], marker="o", capsize=3, color=c, label=nm + " (p50)")
    m = agg(rs, "lat_p95_s"); ax[1].errorbar(levels, [x[0] for x in m], yerr=[x[1] for x in m], marker="s", ls="--", capsize=3, color=c, alpha=.6, label=nm + " (p95)")
ax[0].set_xlabel("Одночасних користувачів"); ax[0].set_ylabel("Пропускна здатність, рішень/с"); ax[0].set_title("Пропускна здатність (5 повторів)"); ax[0].legend(fontsize=8); ax[0].set_ylim(0)
ax[1].set_xlabel("Одночасних користувачів"); ax[1].set_ylabel("Затримка заявка → рішення, с"); ax[1].set_title("Затримка"); ax[1].legend(fontsize=7)
def bd(rs): 
    ks = ["api_get_s", "model_s", "chain_s", "post_s"]; return [np.mean([r["oracle_breakdown_s"][k] for r in rs if r["oracle_breakdown_s"]]) for k in ks]
lab = ["читання\nанкети (API)", "модель +\nпояснення", "транзакція\nв ланцюг", "збереження\nрішення (API)"]
xx = np.arange(4); ax[2].bar(xx - 0.2, bd(bef), 0.4, color=GRAY, label="до"); ax[2].bar(xx + 0.2, bd(aft), 0.4, color=GREEN, label="після")
ax[2].set_xticks(xx, lab, fontsize=8); ax[2].set_ylabel("Час на одну заявку в оракулі, с"); ax[2].set_title("Розклад по компонентах оракула"); ax[2].legend()
save(fig, "exp-03-load")
json.dump({"levels": levels, "before": {k: agg(bef, k) for k in ("throughput_per_s", "lat_p50_s", "lat_p95_s")}, "after": {k: agg(aft, k) for k in ("throughput_per_s", "lat_p50_s", "lat_p95_s")},
           "breakdown_before": bd(bef), "breakdown_after": bd(aft)}, open(os.path.join(ROOT, "experiments", "results", "e3_summary.json"), "w"), default=float, indent=1)

# ---------------------------------------------------------------- Е4: час повного сценарію з розкладом
def comp(d):
    s = d["scenarios"]; med = lambda k: st.median([x[k] for x in s])
    return [med("api_save_s"), med("request_tx_s"), med("oracle_pipeline_s"), med("fund_s"), med("withdraw_b_s") + med("withdraw_l_s"), med("repay_s")]
names = ["збереження анкети (API)", "заявка (tx)", "оракул: від заявки до схвалення", "фінансування (tx)", "виведення коштів ×2 (tx)", "погашення (tx)"]
cols = [GRAY, BLUE, GREEN, ORANGE, "#7a4bd6", RED]
fig, ax = plt.subplots(figsize=(9, 4.2))
for i, (nm, d) in enumerate((("Hardhat (локально)", loc), ("Sepolia", sep))):
    vals = comp(d); left = 0
    for j, v in enumerate(vals):
        ax.barh(i, v, left=left, color=cols[j], label=names[j] if i == 0 else None); left += v
    ax.text(left + 1, i, f"{left:.1f} с", va="center")
ax.set_yticks([0, 1], ["Hardhat (локально)", "Sepolia"]); ax.set_xlabel("Медіанний час повного сценарію, с"); ax.set_title("Повний сценарій і розклад по компонентах"); ax.legend(fontsize=8, loc="center right")
save(fig, "exp-04-breakdown")

# ---------------------------------------------------------------- Е8: централізоване рішення
cen = R("e8_central")
cl = np.array(cen["scenario_latency_s"])
chain_local = [x["total_s"] for x in loc["scenarios"]]; chain_sep = [x["total_s"] for x in sep["scenarios"]]
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
bp = ax[0].boxplot([cl, chain_local, chain_sep], tick_labels=["Централізоване\n(сервер + SQLite)", "Блокчейн\n(Hardhat)", "Блокчейн\n(Sepolia)"], showmeans=True)
ax[0].set_yscale("log"); ax[0].set_ylabel("Повний сценарій, с (лог. шкала)"); ax[0].set_title("Затримка повного сценарію")
thr_c = [np.mean([r["throughput_per_s"] for r in cen["throughput"] if r["users"] == n]) for n in (10, 50, 100)]
thr_b = [np.mean([r["throughput_per_s"] for r in aft if r["users"] == n]) for n in (10, 50, 100)]
xx = np.arange(3); ax[1].bar(xx - 0.2, thr_c, 0.4, color=ORANGE, label="Централізоване"); ax[1].bar(xx + 0.2, thr_b, 0.4, color=GREEN, label="Блокчейн (локально, оптимізований оракул)")
ax[1].set_xticks(xx, ["10", "50", "100"]); ax[1].set_xlabel("Одночасних користувачів"); ax[1].set_ylabel("Рішень за секунду"); ax[1].set_title("Пропускна здатність"); ax[1].legend(fontsize=8)
save(fig, "exp-09-central")

# ---------------------------------------------------------------- Вартість
gas_local = {"requestLoan": a["requestLoan (перша заявка адреси)"], "submitScore": a["submitScore (схвалення)"], "fund": a["fund"], "repay": a["repay"], "withdraw": a["withdraw (позичальник)"]}
gs = sep["gas"]; gas_sep = {"requestLoan": st.median(gs["requestLoan"]), "submitScore": st.median([x for x in gs["submitScore (оракул)"] if x]), "fund": st.median(gs["fund"]), "repay": st.median(gs["repay"]), "withdraw": st.median(gs["withdraw (позичальник)"])}
ETH_USD = 1476; GW = {"L1 1 gwei (звичайна)": 1, "L1 20 gwei (підвищена)": 20}
fig, ax = plt.subplots(figsize=(10, 4.4))
labels = list(gas_local); x = np.arange(len(labels))
for i, (nm, g) in enumerate((("Hardhat-газ, 1 gwei", (gas_local, 1)), ("Hardhat-газ, 20 gwei", (gas_local, 20)), ("Sepolia-газ, 1 gwei", (gas_sep, 1)), ("Sepolia-газ, 20 gwei", (gas_sep, 20)))):
    d, gw = g; ax.bar(x + (i - 1.5) * 0.2, [d[k] * gw * 1e-9 * ETH_USD for k in labels], 0.2, label=nm, color=[BLUE, "#8fa3ee", GREEN, "#8fd3ac"][i])
ax.set_xticks(x, labels); ax.set_ylabel(f"Вартість однієї операції, USD (ETH = {ETH_USD} USD)"); ax.set_title("Вартість операцій у основній мережі (L1) за двох цін газу"); ax.legend(fontsize=8)
save(fig, "exp-10-cost")
json.dump({"gas_local": gas_local, "gas_sepolia_median": gas_sep}, open(os.path.join(ROOT, "experiments", "results", "gas_compare.json"), "w"), default=float, indent=1)
print("графіки готові")
