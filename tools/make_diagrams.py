"""UML-діаграми й схеми для звітів (matplotlib): python tools/make_diagrams.py -> docs/screens/uml-*.png"""
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle, FancyArrowPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screens")
plt.rcParams["font.family"] = "Segoe UI"
INK, BLUE, GREEN, ORANGE, PURPLE, GRAY = "#222", "#3556d8", "#1d8a4f", "#d98a00", "#7a4bd6", "#777"


def canvas(w, h, title=None):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w * 10); ax.set_ylim(0, h * 10); ax.axis("off")
    if title:
        ax.text(w * 5, h * 10 - 1, title, ha="center", va="top", fontsize=13, fontweight="bold")
    return fig, ax


def box(ax, x, y, w, h, text="", fc="#eef2ff", ec=BLUE, fs=9, bold=False, lw=1.5, ls="-", va="center", round_=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.8" if round_ else "square,pad=0", fc=fc, ec=ec, lw=lw, ls=ls))
    if text:
        ax.text(x + w / 2, y + h / 2 if va == "center" else y + h - 1, text, ha="center", va=va, fontsize=fs, fontweight="bold" if bold else "normal", color=INK)


def arrow(ax, p, q, text="", color=INK, ls="-", rad=0.0, fs=8, off=(0, 0.8), style="-|>"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=12, lw=1.3, color=color, ls=ls, connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha="center", va="center", fontsize=fs, color=color, bbox=dict(fc="white", ec="none", pad=0.6))


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def actor(ax, x, y, name):
    ax.add_patch(plt.Circle((x, y + 6), 1.1, fc="white", ec=INK, lw=1.5))
    ax.plot([x, x], [y + 4.9, y + 2.2], c=INK, lw=1.5); ax.plot([x - 1.6, x + 1.6], [y + 4, y + 4], c=INK, lw=1.5)
    ax.plot([x, x - 1.4], [y + 2.2, y], c=INK, lw=1.5); ax.plot([x, x + 1.4], [y + 2.2, y], c=INK, lw=1.5)
    ax.text(x, y - 1.2, name, ha="center", va="top", fontsize=9, fontweight="bold")


def sequence(title, parts, msgs, name, w=12, h=None, note=None):
    nself = sum(1 for m in msgs if m[0] == m[1]); n = len(msgs) - nself
    h = h or (1.6 + (4.6 * n + 5.2 * nself + 6) / 10)
    fig, ax = canvas(w, h, title)
    top = h * 10 - 4.5
    xs = {p: 10 + i * (w * 10 - 20) / (len(parts) - 1) for i, p in enumerate(parts)}
    green = lambda p: any(k in p for k in ("Контракт", "Registry", "LoanBook", "Reputation"))
    for p, x in xs.items():
        box(ax, x - 8.5, top - 4.2, 17, 4.2, p, fc="#e8f5ee" if green(p) else "#eef2ff", ec=GREEN if green(p) else BLUE, fs=8, bold=True)
        ax.plot([x, x], [top - 4.2, 2], c=GRAY, lw=0.9, ls="--")
    y = top - 8
    for i, m in enumerate(msgs):
        a, b, t = m[0], m[1], m[2]; dashed = len(m) > 3 and m[3] == "ret"
        if a == b:
            ax.add_patch(FancyArrowPatch((xs[a], y + 0.3), (xs[a], y - 1.9), arrowstyle="-|>", mutation_scale=10, lw=1.2, color=INK, connectionstyle="arc3,rad=-1.6"))
            ax.text(xs[a] + 3.2, y - 0.8, f"{i + 1}. {t}", fontsize=8, va="center", ha="left")
            y -= 5.2
        else:
            ax.add_patch(FancyArrowPatch((xs[a], y), (xs[b], y), arrowstyle="-|>", mutation_scale=11, lw=1.2, color=GRAY if dashed else INK, ls="--" if dashed else "-"))
            ax.text((xs[a] + xs[b]) / 2, y + 0.7, f"{i + 1}. {t}", fontsize=8, ha="center", va="bottom", color=GRAY if dashed else INK, bbox=dict(fc="white", ec="none", pad=0.3))
            y -= 4.6
    save(fig, name)


# ================================================================= 1. діаграма варіантів використання
fig, ax = canvas(13, 9, "Діаграма варіантів використання CreditChain")
ax.add_patch(Rectangle((22, 3), 78, 82, fc="#fafbff", ec=GRAY, lw=1.2)); ax.text(61, 83, "Система CreditChain", ha="center", fontsize=10, fontweight="bold")
actors = {"Позичальник": (8, 62), "Кредитор": (8, 30), "Оракул\n(ML-сервіс)": (115, 66), "Адміністратор": (115, 40), "Аудитор": (115, 14)}
for n, (x, y) in actors.items(): actor(ax, x, y, n)
ucs = {"UC1 Подати заявку на позику": (45, 74), "UC2 Скасувати заявку": (45, 64), "UC3 Погасити позику": (45, 54), "UC4 Забрати кошти (withdraw)": (45, 44),
       "UC5 Профінансувати схвалену позику": (45, 30), "UC6 Оголосити дефолт": (45, 20), "UC7 Оцінити заявку моделлю\nі записати результат": (83, 70),
       "UC8 Зареєструвати версію моделі": (83, 56), "UC9 Замінити оракула / пауза": (83, 44), "UC10 Переглянути рішення\nі чинники": (83, 30), "UC11 Перевірити цілісність анкети": (83, 18), "UC12 Переглянути історію рішень (аудит)": (83, 8)}
for t, (x, y) in ucs.items():
    ax.add_patch(Ellipse((x, y), 31, 7 if "\n" not in t else 8.4, fc="#eef2ff", ec=BLUE, lw=1.3)); ax.text(x, y, t, ha="center", va="center", fontsize=7.6)
L = lambda a, u: ax.plot([actors[a][0] + (2 if actors[a][0] < 50 else -2), ucs[u][0] + (-15.5 if actors[a][0] < 50 else 15.5)], [actors[a][1] + 3, ucs[u][1]], c=INK, lw=0.9)
for u in ["UC1 Подати заявку на позику", "UC2 Скасувати заявку", "UC3 Погасити позику", "UC4 Забрати кошти (withdraw)", "UC10 Переглянути рішення\nі чинники"]: L("Позичальник", u) if u != "UC10 Переглянути рішення\nі чинники" else None
for u in ["UC5 Профінансувати схвалену позику", "UC6 Оголосити дефолт", "UC4 Забрати кошти (withdraw)"]: L("Кредитор", u)
for u, a in [("UC7 Оцінити заявку моделлю\nі записати результат", "Оракул\n(ML-сервіс)"), ("UC8 Зареєструвати версію моделі", "Адміністратор"), ("UC9 Замінити оракула / пауза", "Адміністратор"),
             ("UC10 Переглянути рішення\nі чинники", "Аудитор"), ("UC11 Перевірити цілісність анкети", "Аудитор"), ("UC12 Переглянути історію рішень (аудит)", "Аудитор")]: L(a, u)
arrow(ax, (45, 70.6), (70, 70.4), "«include»", ls="--", color=GRAY, off=(0, 1.2), fs=7)
save(fig, "uml-01-usecase")

# ================================================================= 2. діаграма компонентів
def poly(ax, pts, text=None, tpos=None, color=INK, ls="-", fs=8):
    xs, ys = zip(*pts)
    ax.plot(xs[:-1], ys[:-1], c=color, lw=1.3, ls=ls)
    arrow(ax, pts[-2], pts[-1], color=color, ls=ls)
    if text:
        ax.text(tpos[0], tpos[1], text, ha="center", va="center", fontsize=fs, color=color, bbox=dict(fc="white", ec="none", pad=0.8))

fig, ax = canvas(13, 8.6, "Діаграма компонентів: що в ланцюгу, що на сервері, що у сховищі")
for (x, y, w, h, t, c) in [(2, 3, 38, 76, "Клієнт (браузер)", "#f3f6ff"), (45, 3, 40, 76, "Сервер (Python)", "#fff8ec"), (90, 3, 38, 76, "Блокчейн (Sepolia / Hardhat)", "#effaf3")]:
    ax.add_patch(Rectangle((x, y), w, h, fc=c, ec=GRAY, lw=1.2)); ax.text(x + w / 2, y + h - 2, t, ha="center", va="top", fontsize=10.5, fontweight="bold")
box(ax, 6, 56, 30, 10, "Вебінтерфейс (HTML + ethers v6)\nекрани: позичальник, кредитор,\nрішення моделі, аудит, адмін", fs=8)
box(ax, 6, 36, 30, 8, "MetaMask (підпис транзакцій)", fs=8.5, fc="#fff", ec=ORANGE)
box(ax, 51, 60, 30, 9, "API (FastAPI): анкети, пояснення,\nкартки моделей, перевірка хешів", fs=8, fc="#fff3d6", ec=ORANGE)
box(ax, 51, 44, 30, 11, "Сервіс-оракул (Python, web3.py)\nпідписує та надсилає результат;\nповтори, ідемпотентність, журнал", fs=8, fc="#fff3d6", ec=ORANGE)
box(ax, 51, 29, 30, 8, "ML-модель (RF / MLP, joblib)\nкалібрування + пояснення", fs=8, fc="#fff3d6", ec=ORANGE)
box(ax, 51, 8, 30, 14, "Сховище поза ланцюгом (SQLite):\nанкети (персональні дані),\nпояснення рішень, стан оракула", fs=8, fc="#fff", ec=GRAY)
box(ax, 95, 58, 28, 10, "LoanBook\nавтомат станів позики, ролі,\nescrow, pause, EIP-712", fs=8, fc="#e8f5ee", ec=GREEN)
box(ax, 95, 40, 28, 10, "ModelRegistry\nверсії моделей: хеш файлу,\nхеш картки, поріг", fs=8, fc="#e8f5ee", ec=GREEN)
box(ax, 95, 20, 28, 10, "BorrowerReputation\nлічильники погашень / дефолтів", fs=8, fc="#e8f5ee", ec=GREEN)
arrow(ax, (21, 56), (21, 44), "підпис", off=(5, 0))
arrow(ax, (36, 62), (51, 64.5), "REST", off=(0, 2.5))
poly(ax, [(21, 36), (21, 6), (92, 6), (92, 63), (95, 63)], "tx: requestLoan / fund / repay / withdraw", (55, 6), color="#555")
arrow(ax, (66, 60), (66, 55), "GET анкета", off=(8, 0.0), fs=7.5)
arrow(ax, (66, 44), (66, 37), "pd + чинники", off=(8, 0), fs=7.5)
poly(ax, [(51, 66), (47, 66), (47, 15), (51, 15)], "SQL", (47, 40), color=GRAY, ls="--", fs=7)
arrow(ax, (81, 51), (95, 66), "submitScore", color=BLUE, off=(-1.5, 3.2), fs=7.5)
arrow(ax, (95, 61), (81, 49), "LoanRequested", color=GREEN, off=(3.5, -3.2), fs=7.5)
arrow(ax, (109, 58), (109, 50), "decisionParams()", off=(10, 0), fs=7.5)
poly(ax, [(123, 63), (126, 63), (126, 25), (123, 25)], "recordRepaid", (126, 44), fs=7)
save(fig, "uml-02-components")

# ================================================================= 3. діаграма класів
fig, ax = canvas(16, 6.0, "Діаграма класів смарт-контрактів")
def cls(x, y, w, name, stereo, attrs, ops, ec, h=None):
    h = h or (10.2 + 1.65 * (len(attrs) + len(ops)))
    ax.add_patch(Rectangle((x, y), w, h, fc="white", ec=ec, lw=1.6)); ax.add_patch(Rectangle((x, y + h - 5), w, 5, fc=ec, ec=ec, alpha=0.18))
    ax.text(x + w / 2, y + h - 1.0, stereo, ha="center", va="top", fontsize=7, color=GRAY); ax.text(x + w / 2, y + h - 2.7, name, ha="center", va="top", fontsize=10.5, fontweight="bold")
    yy = y + h - 6.2
    for a in attrs: ax.text(x + 1, yy, a, fontsize=6.9, va="top", family="Consolas"); yy -= 1.65
    ax.plot([x, x + w], [yy - 0.15, yy - 0.15], c=ec, lw=1); yy -= 1.0
    for o in ops: ax.text(x + 1, yy, o, fontsize=6.9, va="top", family="Consolas"); yy -= 1.65
    return x, y, w, h
lb = cls(2, 2, 64, "LoanBook", "«contract» AccessControl, Pausable, ReentrancyGuard, EIP712",
    ["ORACLE_ROLE, PAUSER_ROLE : bytes32", "registry : IModelRegistry  reputation : IBorrowerReputation", "_loans : Loan[]   pending : mapping(address->uint256)", "totalPending, openRequests[address]", "struct Loan{borrower, lender, principal, pdBps, rateBps,", "  durationDays, state, requestedAt, scoredAt, fundedAt,", "  featuresHash, inputHash, modelVersion}", "enum State{None,Requested,Approved,Rejected,Cancelled,", "  Funded,Repaid,Defaulted}"],
    ["+requestLoan(principal, days, featuresHash) : id   «whenNotPaused»", "+submitScore(id, pdBps, version, inputHash)   «onlyRole(ORACLE)»", "+submitScoreSigned(id, pd, version, inputHash, deadline, sig)", "+fund(id) payable   +repay(id) payable   +cancel(id)", "+markDefault(id)   +withdraw()   «nonReentrant»", "+replaceOracle(old, new)   +pause()   +unpause()", "+getLoan(id)  +getLoans(offset, limit)  +repayAmountOf(id)", "+getBorrowerLoans(addr, offset, limit)  +scoreDigest(...)", "events: LoanRequested, LoanScored, LoanFunded, LoanRepaid,", "  LoanDefaulted, LoanCancelled, Withdrawn, OracleReplaced", "errors: InvalidState, WrongAmount, ApprovalExpired, ..."], GREEN)
mr = cls(84, 27, 62, "ModelRegistry", "«contract» AccessControl, IModelRegistry",
    ["MODEL_ADMIN_ROLE : bytes32", "_versions : mapping(bytes32->ModelVersion)", "struct ModelVersion{modelHash, cardHash, thresholdBps,", "  registeredAt, active, name}"],
    ["+registerVersion(id, name, modelHash, cardHash, thr)", "+setActive(id, bool)   +setThreshold(id, bps)", "+isActive(id)  +thresholdOf(id)  +decisionParams(id)", "+getVersion(id)  +getVersionIds(offset, limit)", "events: ModelRegistered, ModelActiveChanged, ThresholdChanged"], BLUE)
br = cls(84, 2, 62, "BorrowerReputation", "«contract» AccessControl, IBorrowerReputation",
    ["RECORDER_ROLE : bytes32", "_records : mapping(address->Record)", "struct Record{repaid, defaulted, volumeRepaid, lastUpdate}"],
    ["+recordRepaid(borrower, principal)   «onlyRole(RECORDER)»", "+recordDefault(borrower, principal)", "+getRecord(borrower)", "events: RepaymentRecorded, DefaultRecorded"], ORANGE)
arrow(ax, (66, 38), (84, 38), "registry.decisionParams()", color=BLUE, off=(0, 2.0)); arrow(ax, (66, 14), (84, 14), "reputation.record*()", color=ORANGE, off=(0, 2))
ax.text(80, 53.7, "«interface» IModelRegistry, IBorrowerReputation: LoanBook зв’язаний з реєстром і репутацією лише через інтерфейси", fontsize=7.8, color=GRAY, ha="center")
save(fig, "uml-03-classes")

# ================================================================= 4-5. діаграми послідовності
sequence("Діаграма послідовності 1: шлях результату моделі до контракту", ["Позичальник\n(браузер)", "API\n(FastAPI)", "Контракт\nLoanBook", "Оракул\n(сервіс)", "ML-модель", "Контракт\nModelRegistry"], [
    ("Позичальник\n(браузер)", "API\n(FastAPI)", "POST /applications (анкета)"), ("API\n(FastAPI)", "API\n(FastAPI)", "валідація, SHA-256"), ("API\n(FastAPI)", "Позичальник\n(браузер)", "hash анкети", "ret"),
    ("Позичальник\n(браузер)", "Контракт\nLoanBook", "requestLoan(сума, строк, hash)"), ("Контракт\nLoanBook", "Оракул\n(сервіс)", "подія LoanRequested(id, hash)", "ret"),
    ("Оракул\n(сервіс)", "API\n(FastAPI)", "GET /applications/{hash}"), ("Оракул\n(сервіс)", "Оракул\n(сервіс)", "перевірка SHA-256 і діапазонів"),
    ("Оракул\n(сервіс)", "ML-модель", "predict_pd(анкета)"), ("ML-модель", "Оракул\n(сервіс)", "pd, головні чинники", "ret"),
    ("Оракул\n(сервіс)", "Контракт\nLoanBook", "submitScore(id, pd, версія, хеш входу)"), ("Контракт\nLoanBook", "Контракт\nModelRegistry", "decisionParams(версія)"), ("Контракт\nModelRegistry", "Контракт\nLoanBook", "active, поріг", "ret"),
    ("Контракт\nLoanBook", "Контракт\nLoanBook", "pd ≤ поріг ? Approved : Rejected"), ("Оракул\n(сервіс)", "API\n(FastAPI)", "POST /decisions/{id} (пояснення, tx)"), ("Контракт\nLoanBook", "Позичальник\n(браузер)", "подія LoanScored → оновлення інтерфейсу", "ret")], "uml-04-seq-scoring", w=15)
sequence("Діаграма послідовності 2: фінансування, погашення й виведення коштів", ["Кредитор", "Позичальник", "Контракт\nLoanBook", "Контракт\nBorrowerReputation"], [
    ("Кредитор", "Контракт\nLoanBook", "fund(id) + principal ETH"), ("Контракт\nLoanBook", "Контракт\nLoanBook", "Approved → Funded; pending[позичальник] += principal"),
    ("Позичальник", "Контракт\nLoanBook", "withdraw()"), ("Контракт\nLoanBook", "Позичальник", "ETH (pending обнулено ДО переказу)", "ret"),
    ("Позичальник", "Контракт\nLoanBook", "repay(id) + principal + відсотки"), ("Контракт\nLoanBook", "Контракт\nLoanBook", "Funded → Repaid; pending[кредитор] += сума"),
    ("Контракт\nLoanBook", "Контракт\nBorrowerReputation", "recordRepaid(позичальник, principal)"), ("Кредитор", "Контракт\nLoanBook", "withdraw()"), ("Контракт\nLoanBook", "Кредитор", "ETH з відсотками", "ret"),
    ("Кредитор", "Контракт\nLoanBook", "[альтернатива] markDefault(id) після строку + 3 дні"), ("Контракт\nLoanBook", "Контракт\nBorrowerReputation", "recordDefault(позичальник, principal)")], "uml-05-seq-payment", w=13)

# ================================================================= 6. діаграма станів
fig, ax = canvas(14, 7.6, "Діаграма станів головної сутності Loan")
def st(x, y, t, fc, ec):
    ax.add_patch(FancyBboxPatch((x, y), 20, 8, boxstyle="round,pad=0.01,rounding_size=3", fc=fc, ec=ec, lw=1.8)); ax.text(x + 10, y + 4, t, ha="center", va="center", fontsize=10, fontweight="bold")
def final(x, y):
    ax.add_patch(plt.Circle((x, y), 1.5, fc="white", ec=INK, lw=1.4)); ax.add_patch(plt.Circle((x, y), 0.75, color=INK))
ax.add_patch(plt.Circle((4, 40), 1.6, color=INK))
st(10, 36, "Requested", "#fff3cd", ORANGE); st(48, 56, "Approved", "#e3ebff", BLUE); st(72, 22, "Rejected", "#fbe1e1", "#c23a3a")
st(88, 56, "Funded", "#e0f3f8", "#0a6b85"); st(114, 66, "Repaid", "#dcf4e6", GREEN); st(114, 42, "Defaulted", "#f6d7d7", "#8b1d1d"); st(10, 8, "Cancelled", "#ececec", GRAY)
arrow(ax, (5.6, 40), (10, 40), "requestLoan", off=(0, 3), fs=7.5)
arrow(ax, (30, 42), (48, 59), "submitScore:\npd ≤ поріг", off=(-3, 5), fs=7.5, color=BLUE)
arrow(ax, (30, 38), (72, 28), "submitScore: pd > поріг", off=(0, -3.2), fs=7.5, color="#c23a3a")
arrow(ax, (20, 36), (20, 16), "cancel", off=(3, 0), fs=7.5, color=GRAY)
arrow(ax, (52, 56), (28, 16), "cancel (схвалена,\nще не профінансована)", off=(14, -2), fs=7.5, color=GRAY, rad=0.0)
arrow(ax, (68, 60), (88, 60), "fund (точна сума)", off=(0, 2.8), fs=7.5)
arrow(ax, (108, 62), (114, 69), "repay (до строку)", off=(-4, 5), fs=7.5, color=GREEN)
arrow(ax, (108, 57), (114, 49), "markDefault\n(строк + 3 дні)", off=(-6, -3), fs=7.5, color="#8b1d1d")
ax.text(78, 70, "схвалення діє 7 днів, після цього fund() відхиляється", fontsize=7.4, color=GRAY, ha="center")
final(94, 26); final(136, 70); final(136, 46); final(32, 12)
save(fig, "uml-06-states")

# ================================================================= 7. діаграма розгортання
fig, ax = canvas(13, 7.6, "Діаграма розгортання")
nodes = [(3, 45, 30, 26, "Пристрій користувача", ["Браузер: вебзастосунок", "MetaMask (ключі)"], BLUE), (45, 45, 38, 26, "Сервер застосунку (ПК / VPS)", ["uvicorn: API :8000", "oracle/service.py + модель", "SQLite: анкети, стан"], ORANGE),
         (95, 45, 32, 26, "Постачальник RPC (Alchemy)", ["JSON-RPC Sepolia", "(ключ у змінній середовища)"], GRAY), (95, 5, 32, 32, "Ethereum Sepolia", ["LoanBook", "ModelRegistry", "BorrowerReputation"], GREEN),
         (45, 5, 38, 32, "Локальна розробка", ["Hardhat node :8545 (chainId 31337)", "статичний UI :8080", "pytest / hardhat test"], PURPLE), (3, 5, 30, 32, "Etherscan", ["верифікований код", "перегляд транзакцій"], GRAY)]
for (x, y, w, h, t, items, c) in nodes:
    ax.add_patch(Rectangle((x, y), w, h, fc="#fafbff", ec=c, lw=1.8)); ax.text(x + w / 2, y + h - 1.5, f"«device» {t}", ha="center", va="top", fontsize=8.6, fontweight="bold", color=c)
    for i, it in enumerate(items): box(ax, x + 3, y + h - 8 - i * 6.8, w - 6, 5, it, fs=7.8, fc="white", ec=c, lw=1.1)
arrow(ax, (33, 60), (45, 60), "HTTP/REST", off=(0, 1.8), fs=7.5); arrow(ax, (83, 60), (95, 60), "JSON-RPC (HTTPS)", off=(0, 1.8), fs=7.5)
arrow(ax, (111, 45), (111, 37), "транзакції", off=(8, 0), fs=7.5); arrow(ax, (33, 52), (95, 40), "tx через MetaMask", rad=0.2, off=(0, -5), fs=7.5)
save(fig, "uml-07-deployment")

# ================================================================= 8. конвеєр ML
fig, ax = canvas(15, 4.2, "Конвеєр машинного навчання: від сирих даних до виклику контракту")
steps = ["UCI German\nCredit\n(1000 × 21)", "Очищення,\nвиключення\nчутливих\nознак", "One-hot,\nмасштаб,\nпохідні\nознаки", "Стратифіковане\nрозбиття\n60/20/20\n(SEED=42)", "Базовий метод,\nRF, MLP,\nпідбір на\nвалідації", "Калібрування\nPlatt, поріг\nза вартістю\nпомилок", "Оцінка на\nтесті, CI,\nSHAP,\nкартка", "SHA-256\nфайлу →\nModelRegistry", "Оракул:\npd + версія +\nхеш входу →\nLoanBook"]
for i, s in enumerate(steps):
    x = 2 + i * 16.3
    box(ax, x, 8, 14.2, 24, s, fs=8, fc="#e8f5ee" if i >= 7 else "#eef2ff", ec=GREEN if i >= 7 else BLUE)
    if i: arrow(ax, (x - 2.1, 20), (x, 20))
save(fig, "uml-08-ml-pipeline")

# ================================================================= 9. діаграма Ганта (ЛР 2-4)
fig, ax = plt.subplots(figsize=(11, 4.6))
tasks = [("ЛР 2: уточнення проєкту, контракти", 1, 2.0, BLUE), ("ЛР 2: тести, Slither, газ", 2.5, 1.5, BLUE), ("ЛР 2: розгортання Sepolia, скрипти", 3.5, 1.0, BLUE),
         ("ЛР 3: підготовка даних, базова модель", 4.0, 1.5, GREEN), ("ЛР 3: моделі, підбір, графіки", 5.0, 1.5, GREEN), ("ЛР 3: оракул, API, інтерфейс", 5.5, 2.0, GREEN),
         ("ЛР 4: експерименти (затримка, навантаження)", 7.0, 1.5, ORANGE), ("ЛР 4: безпека, порівняння з централізованим", 8.0, 1.5, ORANGE), ("ЛР 4: звіт, презентація, демо", 9.0, 1.0, ORANGE)]
for i, (t, s, d, c) in enumerate(tasks):
    ax.barh(len(tasks) - i, d, left=s, color=c, alpha=0.85, height=0.55)
ax.set_yticks(range(len(tasks), 0, -1), [t[0] for t in tasks], fontsize=8.5); ax.set_xlabel("Тиждень семестру"); ax.set_xlim(1, 10.2)
ax.set_title("Календарний план на ЛР 2–4 (виконавець: Никифорова А.Д.)", fontweight="bold"); ax.grid(axis="x", alpha=0.3)
fig.savefig(os.path.join(OUT, "uml-09-gantt.png"), dpi=150, bbox_inches="tight", facecolor="white"); plt.close(fig)
print("діаграми готові")
