"""Тези доповіді (2–3 сторінки): python tools/build_theses.py"""
import os
import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\nasni\OneDrive\Рабочий стол\уник 4\блокчейн\лр4_Никифорова_А.Д._ПЗПІ-23-7_тези_доповіді.docx"
d = docx.Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(1.5), Cm(2), Cm(2)
st = d.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(14)


def P(text, bold=False, align=None, indent=True, italic=False, size=None, after=0):
    p = d.add_paragraph()
    r = p.add_run(text); r.bold, r.italic = bold, italic
    if size: r.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.15
    if indent: p.paragraph_format.first_line_indent = Cm(1.25)
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.JUSTIFY
    return p

P("УДК 004.77:336.77", indent=False, align=WD_ALIGN_PARAGRAPH.LEFT, size=12)
P("МІКРОКРЕДИТИ З ОЦІНКОЮ РИЗИКУ МОДЕЛЛЮ МАШИННОГО НАВЧАННЯ НА БЛОКЧЕЙНІ: ЕКСПЕРИМЕНТАЛЬНА ОЦІНКА", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=6)
P("Никифорова А. Д., студентка гр. ПЗПІ-23-7", indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, italic=True)
P("Харківський національний університет радіоелектроніки, кафедра програмної інженерії, м. Харків, Україна", indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, italic=True, size=12, after=8)
P("Вступ. Платформи кредитування між людьми мусять швидко оцінювати ризик неповернення й водночас пояснювати, що ця оцінка не змінена пізніше. "
  "Протоколи децентралізованих фінансів уникають оцінки ризику, вимагаючи надмірної застави 120–300 % [1], тоді як класичні платформи тримають рішення у власних базах. "
  "Мета роботи: створити систему CreditChain, у якій модель машинного навчання оцінює ймовірність дефолту, а смарт-контракт фіксує результат, версію моделі й хеш вхідних даних, "
  "та експериментально оцінити її затримку, вартість, пропускну здатність, якість моделі й безпеку.")
P("Система. Три контракти Solidity (LoanBook, ModelRegistry, BorrowerReputation) реалізують позику як скінченний автомат із вісьмома станами, ролі, паузу й виплати за схемою pull; "
  "сервіс-оракул отримує подію про заявку, перевіряє SHA-256 анкети, що зберігається поза ланцюгом, викликає модель Random Forest і записує в контракт pd, версію моделі й хеш входу. "
  "Контракт сам схвалює заявку, якщо pd не перевищує порогу версії моделі з реєстру. Дані: UCI German Credit (1000 записів); поріг обрано за вартістю помилок 5·FN + 1·FP. "
  "Контракти розгорнуто в Sepolia, код верифіковано в Etherscan.")
P("Результати. Підтвердження транзакції в Sepolia займає в медіані 11,8 с (один слот), повний сценарій позики 83 с, локально 1,9 с. Газ повного сценарію після трьох оптимізацій "
  "становить 550 935 (було 740 104), але на мережі Sepolia виміряно у 1,4–3,4 раза більше, ніж локально. Газ requestLoan не залежить від кількості записів у контракті. "
  "Вузьким місцем виявився оракул: пояснення рішення, що викликало модель для кожної з 18 ознак окремо, займало 0,7 с з 0,78 с обробки заявки; пакетний виклик підняв пропускну здатність із 1,2 до 5,6 рішення/с за 100 користувачів. "
  "Random Forest (ROC-AUC 0,790) значуще перевершує базовий метод у крос-валідації (ΔAUC = +0,049, p = 0,007), але на тесті з 200 записів різниця статистично не доведена. "
  "Підміна 30 % категорій у анкеті знижує AUC до 0,69–0,73, шум у числових полях майже не впливає. Централізований аналог на тій самій моделі швидший у понад 1 000 разів у Sepolia, але не виявив підміни рішення адміністратором бази.")
P("Безпека. З дев’яти практичних атак вісім відбито (виклик без ролі, підроблений підпис EIP-712, replay, підміна анкети, аномальні дані, front-running, компрометація ключа оракула, недоплата). "
  "Успішною виявилась лише маніпуляція анкетою: три неправдиві відповіді переводять ризикованого заявника з pd 0,72 до 0,05. Це вказує на пріоритетний напрям: прив’язка декларованих даних до параметрів позики та їхня верифікація.")
P("Висновки. Блокчейн виправдовує свою ціну лише частково: він дає незмінність рішень і ескроу без посередника, але в десятки й сотні разів повільніший та дорожчий за централізований варіант; "
  "затримку визначає консенсус, а не модель. Подальші кроки: кілька оракулів із голосуванням, паралельна обробка заявок, перенесення в мережу другого рівня, більший обсяг даних.")
P("Література", bold=True, indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
for i, s in enumerate([
    "Azoulay T., Carl U., Rottenstreich O. Allowing Blockchain Loans with Low Collateral. arXiv:2306.11620, 2023.",
    "Pasdar A., Lee Y. C., Dong Z. Connect API with Blockchain: A Survey on Blockchain Oracle Implementation. ACM Computing Surveys, 2023, 55(10).",
    "Koç O., Uğur Ö., Kestel A. S. The Impact of Feature Selection and Transformation on Machine Learning Methods in Determining the Credit Scoring. arXiv:2303.05427, 2023.",
    "Репозиторій проєкту: https://github.com/Asya2005/creditchain"], 1):
    p = d.add_paragraph(f"{i}. {s}"); p.paragraph_format.space_after = Pt(0); p.runs[0].font.size = Pt(12)
d.save(OUT); print("збережено", OUT)
