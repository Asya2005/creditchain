# CreditChain: мікрокредити з ML-оцінкою ризику (ЛР 1–4)

Система поєднує **смарт-контракти** (Solidity, Ethereum/Sepolia), **ML-модель** оцінки ймовірності дефолту (Python, scikit-learn),
**сервіс-оракул**, що передає рішення моделі в контракт разом із версією моделі та хешем вхідних даних,
**серверний API** (FastAPI) і **вебінтерфейс** (MetaMask + ethers v6).

Позичальник подає анкету (зберігається поза ланцюгом, у ланцюг іде лише SHA-256) → оракул оцінює ризик моделлю →
контракт автоматично схвалює чи відхиляє заявку за порогом → кредитор фінансує → позичальник повертає з відсотками.
Версія моделі та хеші зберігаються в ланцюгу, тож через рік можна довести, яка модель на яких даних ухвалила рішення.

## Структура

| Каталог | Зміст |
|---|---|
| `contracts/` | `LoanBook` (автомат станів, escrow, pause, EIP-712), `ModelRegistry`, `BorrowerReputation`; `test/` – допоміжні контракти для тестів |
| `test/` | 69 тестів Hardhat: модульні, інтеграційні, негативні, з керуванням часом, fuzz з інваріантами |
| `scripts/` | розгортання, реєстрація моделей, заглушка оракула, наповнення даними, сценарій, запуск стенда |
| `ml/` | дані (UCI German Credit), `src/` (конвеєр, навчання, перенавчання), `notebooks/01_eda.ipynb`, `models/`, `model_cards/`, `reports/` |
| `oracle/` | сервіс-оракул (`service.py`) і його тести |
| `api/` | FastAPI: анкети, пояснення рішень, перевірка цілісності, картки моделей; `tests/` (15 тестів) |
| `frontend/` | вебзастосунок (HTML + ethers v6), `mock-provider.js` для режиму розробки |
| `experiments/` | скрипти експериментів ЛР 4 і сирі результати (`results/*.json`) |
| `docs/` | діаграми, графіки, скриншоти, звіти покриття / газу / Slither |

## Швидкий запуск (Windows, PowerShell)

Потрібні: Node.js ≥ 20, Python ≥ 3.11.

```powershell
npm install
pip install scikit-learn pandas scipy seaborn shap joblib fastapi uvicorn httpx pytest web3 python-dotenv
python ml/src/train.py                 # навчання (SEED = 42), графіки, картки моделей
powershell -ExecutionPolicy Bypass -File scripts/start-local.ps1   # нода + контракти + моделі + API + оракул + UI
# UI: http://localhost:8080/?mock=1   (режим розробки з імітацією MetaMask)   API: http://127.0.0.1:8000/docs
powershell -ExecutionPolicy Bypass -File scripts/stop-local.ps1
```

`docker compose` не використано: у середовищі розробки Docker відсутній, тому одну команду замінює `start-local.ps1`.

## Тести та аналіз

```powershell
npx hardhat test                  # 69 тестів контрактів
npx hardhat coverage              # рядки 100 %, гілки 96,09 %
node scripts/run-gas.js           # звіт газу -> docs/gas-report.txt
slither . --filter-paths "node_modules|contracts/test"
python -m pytest api/tests oracle/tests
GAS_TAG=run npx hardhat run bench/gas.js
```

## Sepolia

Заповніть `.env` за зразком `.env.example` (ключі лише в `.env`, файл у `.gitignore`):

```powershell
node scripts/new-wallets.js                                     # тестові гаманці оракула/позичальника/кредитора
npx hardhat run scripts/fund-test-wallets.js --network sepolia
npm run deploy:sepolia                                          # друкує команди верифікації
npx hardhat run scripts/register-models.js --network sepolia
```

Розгорнуті контракти (chainId 11155111): адреси й посилання на верифікований код наведено у звіті ЛР 2 та в `deployments/sepolia.json`.

## Моделі й версії

| Версія | Модель | Поріг схвалення pd ≤ | Примітка |
|---|---|---|---|
| `rf-v1` | Random Forest + Platt | 15 % | основна, використовується оракулом |
| `mlp-v1` | MLP + Platt | 13 % | порівняння |
| `rf-v2` | RF, перенавчена на train+valid | 15 % | демонстрація процедури перенавчання (`ml/src/retrain.py`) |

Хеші файлів моделей і карток – у `ml/models/registry.json` і в контракті `ModelRegistry`.

## Безпека

Приватні ключі лише в `.env` (не потрапляє в git). Ключ оракула береться зі змінної середовища. Анкети (персональні дані)
не лежать у ланцюгу; право на забуття: `DELETE /applications/{hash}` видаляє анкету, хеш у ланцюгу лишається й нічого не розкриває.

## Обмеження

Дані 1990-х років (1000 записів), модель навчальна, не для реальних кредитних рішень. Інтерфейс перевірено з імітацією MetaMask
(`?mock=1`, лише локально); з реальним MetaMask у Sepolia не запускався.
