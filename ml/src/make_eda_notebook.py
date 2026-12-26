"""Будує й виконує ноутбук первинного аналізу даних: ml/notebooks/01_eda.ipynb (python ml/src/make_eda_notebook.py)."""
import os
import nbformat as nbf
from nbclient import NotebookClient

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
nb = nbf.v4.new_notebook()
C = lambda s: nbf.v4.new_code_cell(s.strip("\n"))
M = lambda s: nbf.v4.new_markdown_cell(s.strip("\n"))
nb.cells = [
M("# Первинний аналіз даних: UCI Statlog (German Credit)\nПроєкт CreditChain, ЛР 1. Джерело: UCI Machine Learning Repository, ліцензія CC BY 4.0, 1000 записів, 20 ознак + ціль."),
C("""
import sys, os
sys.path.insert(0, os.path.abspath('../src'))
import numpy as np, pandas as pd, matplotlib.pyplot as plt
from common import load_raw, COLUMNS, NUM, CAT_ALL, add_derived
from plots import save, C
df = load_raw()
print(df.shape)
df.head()
"""),
M("## 1. Розмір, типи, пропуски"),
C("""
print('Розмір:', df.shape, '| числових ознак:', len(NUM), '| категоріальних:', len(CAT_ALL))
print('Пропуски:', int(df.isna().sum().sum()), '| дублікати рядків:', int(df.duplicated().sum()))
df.describe().T[['mean','std','min','50%','max']].round(1)
"""),
M("**Висновок:** 1000 записів, пропусків і дублікатів немає, тому імпутація не потрібна. Вибірка мала, тому метрики матимуть помітний розкид; його покажемо через повторну крос-валідацію та довірчі інтервали."),
M("## 2. Баланс класів"),
C("""
vc = df['bad'].value_counts().sort_index()
fig, ax = plt.subplots(figsize=(5,3.8))
ax.bar(['Добрий клієнт (0)','Дефолт (1)'], vc.values, color=[C['good'], C['bad']])
for i,v in enumerate(vc.values): ax.text(i, v+8, f"{v} ({v/len(df):.0%})", ha='center')
ax.set_ylabel('Кількість записів'); ax.set_title('Баланс класів цільової змінної')
save(fig, 'eda-01-class-balance'); plt.show()
"""),
M("**Висновок:** дефолтів 30 %. Дисбаланс помірний, але accuracy тут оманлива (відповідь «усі добрі» дає 70 %). Тому оцінюємо за ROC-AUC, PR-AUC, F1, recall за дефолтом і вартістю помилок (5·FN + 1·FP)."),
M("## 3. Розподіл ключових ознак"),
C("""
fig, ax = plt.subplots(1,3, figsize=(13,3.8))
for a,(c,t,u) in zip(ax,[('duration','Строк кредиту','місяців'),('credit_amount','Сума кредиту','DM'),('age','Вік','років')]):
    a.hist(df.loc[df.bad==0,c], bins=25, alpha=.65, color=C['good'], label='добрі'); a.hist(df.loc[df.bad==1,c], bins=25, alpha=.65, color=C['bad'], label='дефолт')
    a.set_xlabel(f'{t}, {u}'); a.set_ylabel('Кількість записів'); a.set_title(t); a.legend()
save(fig, 'eda-02-distributions'); plt.show()
print(df[['duration','credit_amount','age']].skew().round(2).to_dict())
"""),
M("**Висновок:** сума кредиту має правосторонній розподіл (асиметрія > 1.9), тому додаємо log(1+сума). Дефолти зсунуті в бік довших і більших кредитів."),
M("## 4. Викиди"),
C("""
fig, ax = plt.subplots(1,2, figsize=(11,3.9))
for a,(c,t) in zip(ax,[('credit_amount','Сума кредиту, DM'),('duration','Строк, місяців')]):
    a.boxplot([df.loc[df.bad==0,c], df.loc[df.bad==1,c]], tick_labels=['добрі','дефолт'], showfliers=True, flierprops=dict(markersize=3))
    a.set_ylabel(t); a.set_title('Діаграма розмаху: '+t)
save(fig, 'eda-03-outliers'); plt.show()
q1,q3 = df.credit_amount.quantile([.25,.75]); iqr=q3-q1
print('Викидів за правилом 1.5·IQR (сума):', int((df.credit_amount>q3+1.5*iqr).sum()), 'із', len(df))
"""),
M("**Висновок:** викиди є лише у великих сумах (~7 %). Це реальні великі кредити, а не помилки даних, тому їх не видаляємо. Дерева до них нечутливі, а для регресії й нейромережі використовуємо логарифм."),
M("## 5. Кореляційна матриця"),
C("""
X = add_derived(df[NUM]); X['bad'] = df['bad']
cm = X.corr()
fig, ax = plt.subplots(figsize=(7,5.6))
im = ax.imshow(cm, cmap='RdBu_r', vmin=-1, vmax=1); ax.grid(False)
ax.set_xticks(range(len(cm)), cm.columns, rotation=45, ha='right', fontsize=8); ax.set_yticks(range(len(cm)), cm.columns, fontsize=8)
for (i,j),v in np.ndenumerate(cm.values): ax.text(j,i,f'{v:.2f}',ha='center',va='center',fontsize=7)
fig.colorbar(im, ax=ax, label='Коефіцієнт кореляції Пірсона'); ax.set_title('Кореляційна матриця числових ознак і цілі')
save(fig, 'eda-04-correlation'); plt.show()
print(cm['bad'].drop('bad').sort_values(key=abs, ascending=False).round(2).to_dict())
"""),
M("**Висновок:** найсильніша лінійна залежність з дефолтом у строку (≈0.21) і суми (≈0.15); між собою вони корелюють (≈0.62), тому для логістичної регресії потрібна регуляризація. Жодна ознака не корелює з ціллю підозріло сильно (>0.5)."),
M("## 6. Частка дефолтів за категоріями"),
C("""
fig, ax = plt.subplots(1,2, figsize=(13,4.2))
for a,(c,t) in zip(ax,[('checking_status','Статус поточного рахунку'),('purpose','Мета кредиту')]):
    g = df.groupby(c)['bad'].agg(['mean','size']).sort_values('mean')
    a.barh(g.index, g['mean']*100, color=C['bad'])
    for i,(m,n) in enumerate(zip(g['mean'],g['size'])): a.text(m*100+1, i, f'n={n}', va='center', fontsize=8)
    a.set_xlabel('Частка дефолтів, %'); a.set_title(t); a.axvline(30, ls=':', color='gray')
save(fig, 'eda-05-default-by-category'); plt.show()
"""),
M("**Висновок:** статус рахунку A14 (рахунку немає) дає ~12 % дефолтів, A11 (баланс < 0) ~49 %, тобто це найсильніша категоріальна ознака. У деяких категорій мети дуже мало записів (n < 15), що збільшує шум оцінок."),
M("## 7. Чи «підглядає» якась ознака в ціль? (витік)"),
C("""
from sklearn.feature_selection import mutual_info_classif
Xd = df.drop(columns='bad').copy()
for c in CAT_ALL: Xd[c] = Xd[c].astype('category').cat.codes
mi = pd.Series(mutual_info_classif(Xd, df['bad'], discrete_features=[c in CAT_ALL for c in Xd.columns], random_state=42), index=Xd.columns).sort_values()
fig, ax = plt.subplots(figsize=(7,5.2)); ax.barh(mi.index, mi.values, color='#7a4bd6')
ax.set_xlabel('Взаємна інформація з ціллю, нат'); ax.set_title('Інформативність ознак щодо дефолту'); save(fig, 'eda-06-mutual-info'); plt.show()
print(mi.tail(4).round(3).to_dict())
"""),
M("**Висновок:** жодна ознака не має аномально високої інформативності, тобто ознак «з майбутнього» немає. Набір не містить часу і ідентифікатора клієнта (кожен запис належить окремій людині), тому розбиваємо випадково зі стратифікацією за класом (60/20/20), що не створює витоку між вибірками. Чутливі ознаки (стать/сімейний стан, статус іноземного працівника) виключаємо з моделі з етичних міркувань."),
]
nbf.write(nb, os.path.join(ROOT, "ml", "notebooks", "01_eda.ipynb"))
NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": os.path.join(ROOT, "ml", "notebooks")}}).execute()
nbf.write(nb, os.path.join(ROOT, "ml", "notebooks", "01_eda.ipynb"))
print("ноутбук виконано")
