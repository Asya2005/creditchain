"""Презентація до ЛР 4 (12 слайдів): python tools/build_pptx.py"""
import json
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Cm, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCR = os.path.join(ROOT, "docs", "screens")
OUT = r"C:\Users\nasni\OneDrive\Рабочий стол\уник 4\блокчейн\лр4_Никифорова_А.Д._ПЗПІ-23-7_презентація.pptx"
M = json.load(open(os.path.join(ROOT, "ml", "reports", "metrics.json"), encoding="utf-8"))["results"]
E3 = json.load(open(os.path.join(ROOT, "experiments", "results", "e3_summary.json"), encoding="utf-8"))
RS = lambda n: json.load(open(os.path.join(ROOT, "experiments", "results", n + ".json"), encoding="utf-8"))
sp, loc = RS("e1_e4_sepolia"), RS("e1_e4_localhost")
import statistics as st
INK, ACC, GRAY = RGBColor(0x1B, 0x1F, 0x2A), RGBColor(0x35, 0x56, 0xD8), RGBColor(0x67, 0x70, 0x84)

prs = Presentation()
prs.slide_width, prs.slide_height = Cm(33.867), Cm(19.05)
blank = prs.slide_layouts[6]


def text(slide, x, y, w, h, t, size=18, bold=False, color=INK, align=None):
    tb = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
    tf = tb.text_frame
    tf.word_wrap = True
    lines = t if isinstance(t, list) else [t]
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = ln
        p.font.size, p.font.bold, p.font.color.rgb, p.font.name = Pt(size), bold, color, "Segoe UI"
        p.space_after = Pt(6)
        if align:
            p.alignment = align
    return tb


def slide(title, n):
    s = prs.slides.add_slide(blank)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Cm(2.4))
    bar.fill.solid(); bar.fill.fore_color.rgb = RGBColor(0x1B, 0x24, 0x40); bar.line.fill.background()
    text(s, 1.2, 0.5, 30, 1.6, title, 26, True, RGBColor(255, 255, 255))
    text(s, 31.2, 17.9, 2.4, 1, f"{n}/12", 11, False, GRAY, PP_ALIGN.RIGHT)
    return s


def pic(s, name, x, y, w=None, h=None):
    kw = {}
    if w: kw["width"] = Cm(w)
    if h: kw["height"] = Cm(h)
    s.shapes.add_picture(os.path.join(SCR, name + ".png"), Cm(x), Cm(y), **kw)


# 1
s = prs.slides.add_slide(blank)
bg = s.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height); bg.fill.solid(); bg.fill.fore_color.rgb = RGBColor(0x1B, 0x24, 0x40); bg.line.fill.background()
text(s, 2, 5, 30, 3, "CreditChain", 54, True, RGBColor(255, 255, 255))
text(s, 2, 8.6, 30, 3, "Мікрокредити з ML-оцінкою ризику на блокчейні: контракти, оракул, інтерфейс, експерименти", 24, False, RGBColor(0xC9, 0xD2, 0xF5))
text(s, 2, 14.5, 30, 3, ["Лабораторна робота № 4 · Технології блокчейн", "Никифорова А.Д., ст. гр. ПЗПІ-23-7, ХНУРЕ, 2026", "github.com/Asya2005/creditchain"], 16, False, RGBColor(0xC9, 0xD2, 0xF5))

# 2
s = slide("Проблема й ідея", 2)
text(s, 1.5, 3.2, 30, 14, [
    "• Позики між людьми потребують швидкої оцінки ризику й довіри до того, що вона чесна.",
    "• DeFi-кредитування вимагає надмірної застави (120–300 %) [5]; платформи ховають рішення у власній базі.",
    "• Ідея: модель оцінює ймовірність дефолту, а контракт фіксує рішення, версію моделі та хеш вхідних даних.",
    "• У ланцюгу лише суми, стани, хеші; анкети (персональні дані) поза ланцюгом, у ланцюгу SHA-256.",
    "• Контракт сам схвалює чи відхиляє заявку за порогом версії моделі та веде ескроу (pull-платежі).",
    "• Тема обрана як найпростіша придатна; дані UCI German Credit (1000 записів).",
], 20)

# 3
s = slide("Архітектура: що в ланцюгу, що на сервері", 3)
pic(s, "uml-02-components", 6.5, 2.8, h=15.5)

# 4
s = slide("Контракти й автомат станів позики", 4)
pic(s, "uml-06-states", 1.2, 3.0, w=19)
text(s, 21.2, 3.2, 12, 14, ["Три контракти:", "LoanBook, ModelRegistry, BorrowerReputation", "", "Ролі: оракул, адмін, pauser, model admin, recorder", "", "69 тестів Hardhat, рядки 100 %, гілки 96 %", "Slither: 8 → 0 зауважень", "Газ сценарію: 740 104 → 550 935 (−25,6 %)"], 16)

# 5
s = slide("ML: дані, моделі й чесне порівняння", 5)
pic(s, "ml-06-compare", 1.2, 3.0, w=17.5)
b, rf, mlp, lr = M["baseline"], M["rf"], M["mlp"], M["lr"]
text(s, 19.5, 3.2, 13.5, 14, [f"Тест (200 записів), ROC-AUC:", f"• база (LR, 3 ознаки): {b['roc_auc']:.3f}", f"• LR (18 ознак): {lr['roc_auc']:.3f}", f"• Random Forest: {rf['roc_auc']:.3f}", f"• MLP: {mlp['roc_auc']:.3f}", "",
                              "CV 5×3: RF значуще кращий за базу (Δ = +0,049, p = 0,007),", "але на тесті різниця не доведена (ДІ −0,03…+0,07).", "Дані без витоку, SEED = 42, калібрування Платта."], 15)

# 6
s = slide("Інтеграція: шлях результату моделі в контракт", 6)
pic(s, "uml-04-seq-scoring", 0.8, 2.8, w=21.5)
text(s, 23.2, 3.2, 10.0, 14, ["Оракул: повтори, ідемпотентність, журнал;", "ключ у змінній середовища.", "", "Перевіряє SHA-256 анкети;", "аномальні дані не оцінює.", "", "submitScore(pd, версія моделі, хеш входу)"], 15)

# 7
s = slide("Інтерфейс: рішення моделі й аудит", 7)
pic(s, "ui-05-decision-screen", 1.0, 2.8, w=15.6)
pic(s, "ui-14-audit", 17.6, 2.8, w=15.6)

# 8
s = slide("Затримка та газ", 8)
pic(s, "exp-01-latency", 0.8, 3.0, w=16.2)
pic(s, "exp-02-gas-scaling", 17.0, 3.0, w=16.4)
allsp = [x for v in sp["ops"].values() for x in v]
text(s, 1.5, 13.0, 31, 5, [f"Sepolia: медіана {st.median(allsp):.1f} с (слот), повний сценарій ≈ {st.median([x['total_s'] for x in sp['scenarios']]):.0f} с; локально ≈ {st.median([x['total_s'] for x in loc['scenarios']]):.1f} с.",
                          "Газ requestLoan не залежить від кількості записів; registerVersion лінійно від довжини назви.",
                          "Газ у Sepolia у 1,4–3,4 раза більший, ніж у Hardhat: вимірювати треба на цільовій мережі."], 15)

# 9
s = slide("Навантаження: вузьке місце й оптимізація", 9)
pic(s, "exp-03-load", 0.8, 3.0, w=32.2)
text(s, 1.5, 14.0, 31, 4, [f"Було 1,2 рішення/с (оракул: 0,7 с на пояснення). Після пакетного виклику моделі (≈ 15×): {E3['after']['throughput_per_s'][3][0]:.1f} рішення/с за 100 користувачів.",
                          "Ціль 10/с не досягнута: нове вузьке місце — послідовна обробка заявок і опитування."], 15)

# 10
s = slide("Блокчейн чи звичайна база?", 10)
pic(s, "exp-09-central", 1.0, 3.0, w=21)
text(s, 22.5, 3.2, 10.5, 14, ["Централізоване: ≈ 54 мс, ≈ 33 рішення/с.", "Блокчейн: 83 с у Sepolia, ≈ 5,6 рішення/с.", "", "Але адміністратор БД змінив «відхилено» → «схвалено», і система цього не помітила.", "", "Висновок: блокчейн виправдовує ціну лише частково (незмінність, ескроу)."], 15)

# 11
s = slide("Безпека: 9 атак і відмови", 11)
text(s, 1.5, 3.0, 31, 14.5, [
    "• Відбито: виклик без ролі, підроблений підпис EIP-712, replay, підміна анкети, аномальні дані, front-running, компрометація ключа оракула (replaceOracle), недоплата.",
    "• Не відбито: маніпуляція анкетою. Три неправдиві відповіді (рахунок «немає», сума 1000, строк 6 міс.) перетворюють pd 0,72 на 0,05.",
    "• Відмови: оракул недоступний → заявки чекають і обробляються без дублів; API недоступний → заявка не подається; невірна сума → відкат.",
    "• Спотворення даних: шум у числах майже не шкодить, 30 % підміни категорій знижують AUC до 0,69–0,73.",
    "• Модель загроз STRIDE: 10 загроз із залишковим ризиком; найвищий — довіра до декларованих даних.",
], 18)

# 12
s = slide("Висновки й розвиток", 12)
text(s, 1.5, 3.0, 31, 14.5, [
    "• Система працює наскрізно: заявка → оракул → контракт → фінансування → погашення (Hardhat і Sepolia), код верифіковано на Etherscan.",
    "• З 9 нефункціональних вимог виконано 5, частково 3, не виконано 1 (пропускна здатність).",
    "• Затримку визначає консенсус (≈ 12 с на транзакцію), а не ML; вартість у L1 висока, у L2 на порядок менша (оцінка).",
    "• Розвиток: прив’язати анкету до параметрів позики й верифікувати дані; кілька оракулів; паралельна обробка; L2; більше даних.",
    "• Обмеження: навчальні дані, інтерфейс із імітацією MetaMask, один виконавець.",
], 19)
prs.save(OUT)
print("збережено", OUT)
