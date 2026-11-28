# FinTrack: Personal Finance & Budget Management System
**CSE 3206 – Software Engineering Sessional (22 Series)**

FinTrack is a full-stack Personal Finance & Budget Management web application and REST API built with **Python, FastAPI, SQLite, PyTest (TDD + Mocks + Coverage), Selenium, and GitHub Actions CI**.

---

## Key Features (5 Functional Modules)
1. **User & Multi-Wallet Management (`AccountWalletService`)**: Register/authenticate users and track balances across Cash, Bank, and Mobile Wallets (e.g., bKash, DBBL).
2. **Income, Expense & Transfer Transaction Engine (`TransactionService`)**: Record income, expenses, and wallet-to-wallet transfers with automatic multi-currency conversion (`BDT`, `USD`, `EUR`, `GBP`, `INR`).
3. **Monthly Category Budgets & Threshold Alerts (`BudgetService` & `BudgetAlertObserver`)**: Configure category limits and automatically generate `WARNING` ($\ge 80\%$) and `EXCEEDED` ($\ge 100\%$) alerts.
4. **Savings Goals Tracker (`SavingsGoalService`)**: Set target savings goals with deadlines, allocate funds directly from wallets, and monitor completion progress.
5. **Analytics Dashboard & Multi-Format Export (`AnalyticsReportService`)**: Real-time cash-flow KPIs, category expense breakdown, and statement export in **CSV**, **JSON**, and **Markdown** formats.

---

## GoF Design Patterns Implemented (`app/patterns.py`)
* **Factory Method Pattern (Creational)**: `TransactionFactory` creates `IncomeTransaction`, `ExpenseTransaction`, and `TransferTransaction` objects with encapsulated balance validation.
* **Observer Pattern (Behavioral)**: `BudgetAlertObserver` subscribes to `TransactionService` events to evaluate budget thresholds and dispatch alerts asynchronously.
* **Strategy Pattern (Behavioral)**: `ExportStrategy` (`CsvExportStrategy`, `JsonExportStrategy`, `MarkdownReportExportStrategy`) enables runtime switching of report export formats.
* **Adapter Pattern (Structural)**: `CurrencyExchangeAdapter` adapts external forex gateway responses (`ExternalCurrencyGateway`) into the domain `ExchangeRateProvider` interface.

---

## Quick Start

### 1. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Run the Web Application & Interactive Swagger OpenAPI Docs
```powershell
uvicorn app.main:app --reload
```
* **Web Dashboard UI:** `http://127.0.0.1:8000/`
* **Swagger / OpenAPI Interactive Docs:** `http://127.0.0.1:8000/docs`

### 3. Run TDD Unit Tests, Mock Tests & Coverage Summary (PyTest)
```powershell
pytest tests/test_unit_tdd.py --cov=app --cov-report=term-missing
```

### 4. Run Selenium End-to-End UI Tests
```powershell
pytest tests/test_selenium_e2e.py -v
```

---

## Project Structure
```text
├── .github/workflows/ci.yml         # GitHub Actions CI pipeline (PyTest + Coverage + Selenium)
├── app/
│   ├── __init__.py
│   ├── database.py                  # Persistent SQLite repository (ACID transactions)
│   ├── patterns.py                  # 4 GoF Design Patterns (Factory, Observer, Strategy, Adapter)
│   ├── services.py                  # 5 Functional Module service classes
│   ├── main.py                      # FastAPI REST endpoints & Web UI routes
│   └── templates/dashboard.html     # Responsive dark-mode financial dashboard
├── tests/
│   ├── test_unit_tdd.py             # TDD unit tests, mock tests & API contract tests
│   └── test_selenium_e2e.py         # Headless Chrome Selenium E2E browser test
├── PROJECT_REPORT_AND_REFLECTION.md # Complete project report, UML diagram & 620-word reflection essay
└── requirements.txt
```

## Budget Alert Thresholds
- Default Warning Threshold: 80% Warning / 100% Exceeded

## Supported Export Strategies
- CSV (	ext/csv)
- JSON (pplication/json)
- Markdown (	ext/markdown)
