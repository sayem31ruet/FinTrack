# FinTrack: Personal Finance & Budget Management System
**CSE 3206 – Software Engineering Sessional (22 Series) | Full Project Report & Reflection Essay**

---

## 1. Requirements and Process Model

### 1.1 Chosen Process Model: Incremental Agile (Scrum-Inspired)
**Justification:**  
FinTrack comprises five interconnected modules (Wallets, Transactions, Budgets/Alerts, Savings Goals, and Analytics/Exports) where high data integrity and Test-Driven Development (TDD) are mandatory. A rigid **Waterfall** model was rejected because financial rules (such as multi-currency conversion and dynamic budget thresholds) benefit from early feedback and iterative refinement. Using an **Incremental Agile** approach allowed us to:
1. **Increment 1:** Build the persistent SQLite database layer and Module 1 (User & Multi-Wallet Management) with unit tests first.
2. **Increment 2:** Layer Module 2 (Transaction Engine with `TransactionFactory` and `CurrencyExchangeAdapter`) and Module 3 (Budget Threshold Alerts via `BudgetAlertObserver`).
3. **Increment 3:** Deliver Module 4 (Savings Goals), Module 5 (Analytics & `ExportStrategy`), the FastAPI web dashboard, and Selenium E2E tests, verified continuously via GitHub Actions CI.

### 1.2 Functional Requirements & User Stories
| ID | Module | User Story | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **US-01** | Module 1: Users & Wallets | *As a user, I want to create and manage multiple wallets (Cash, Bank, Mobile Wallet like bKash) so that I can track balances separately.* | Wallets store initial balance and currency; negative initial balances are rejected; total net balance sums across all wallets. |
| **US-02** | Module 2: Transaction Engine | *As a user, I want to record Income, Expense, and Wallet-to-Wallet Transfer transactions in BDT or foreign currencies (USD/EUR) so that balances update accurately.* | Foreign currencies auto-convert via `CurrencyExchangeAdapter`; overdraft expenses are blocked; transfers atomically debit source and credit target wallet. |
| **US-03** | Module 3: Budgets & Alerts | *As a user, I want to set monthly spending limits per category so that I am notified when spending reaches 80% (Warning) or 100% (Exceeded).* | `BudgetAlertObserver` automatically evaluates spending after every expense and records `WARNING` ($\ge 80\%$) or `EXCEEDED` ($\ge 100\%$) alerts. |
| **US-04** | Module 4: Savings Goals | *As a user, I want to create savings goals with target amounts and contribute funds directly from my wallets.* | Contributions deduct from the selected wallet, log a savings transaction, compute completion percentage, and transition status from `ACTIVE` to `COMPLETED` at 100%. |
| **US-05** | Module 5: Analytics & Export | *As a user, I want to view my monthly cash-flow summary and export my statements in CSV, JSON, or Markdown report format.* | Dashboard displays live KPIs (Total Balance, Income, Expense, Net Savings) and exports valid `.csv`, `.json`, or `.md` statements at runtime. |

### 1.3 Non-Functional Requirements (NFRs)
1. **Persistence & ACID Reliability:** All data is stored persistently in SQLite (`fintrack.db`) using context-managed transactions that roll back automatically on error.
2. **Extensibility (Open-Closed Principle):** New transaction types, export formats, or notification channels can be added by registering new classes without modifying existing service logic.
3. **Performance & Testability:** Unit test suite executes in `< 1.5 seconds` using isolated in-memory SQLite fixtures (`:memory:`) and mocks, maintaining $\ge 85\%$ statement coverage.
4. **Security:** User passwords are salted and SHA-256 hashed (`hash_password`) prior to persistence; all API payloads are strictly validated using Pydantic schemas.

### 1.4 Prototype / UI Mock-up Layout
```text
+-----------------------------------------------------------------------------------+
| FinTrack: Personal Finance & Budget Manager        [CSV] [JSON] [MD] [Swagger UI] |
+-----------------------------------------------------------------------------------+
| [!] [EXCEEDED] Budget EXCEEDED for Food (2026-11): Spent 2100.00 of 2000.00 BDT   |
+-----------------------------------------------------------------------------------+
|  TOTAL WALLET BALANCE  |     TOTAL INCOME     |    TOTAL EXPENSES   | NET SAVINGS |
|      17,900.00 BDT     |     25,000.00 BDT    |     7,100.00 BDT    | +17,900 BDT |
+------------------------+----------------------+---------------------+-------------+
| 1. WALLETS & ACCOUNTS                         | 2. RECORD INCOME / EXPENSE        |
| [Wallet Name] [Type: BANK v] [Initial Bal]    | [Wallet #1 v] [EXPENSE v]         |
| #1 Main Cash (CASH)          7,900.00 BDT     | [Amount] [BDT/USD v] [Category]   |
| #2 DBBL Nexus (BANK)        10,000.00 BDT     | ( Record Transaction )            |
+-----------------------------------------------+-----------------------------------+
| 3. MONTHLY BUDGETS & THRESHOLDS               | 4. SAVINGS GOALS TRACKER          |
| Food:   2100 / 2000 BDT [##########] EXCEEDED | Laptop Fund: 15000 / 50000 (30%)  |
| Dining: 1700 / 2000 BDT [########--] WARNING  | Emergency:   10000 / 10000 (100%) |
+-----------------------------------------------+-----------------------------------+
```

---

## 2. Design Patterns (4 Patterns Across All 3 GoF Categories)

We implemented **four GoF design patterns** spanning **Creational**, **Structural**, and **Behavioral** categories in [`app/patterns.py`](file:///c:/Users/ASUS/Desktop/3-2/CSE%203206/LAB%206/app/patterns.py).

| # | Pattern & Category | Implementation in FinTrack | Problem It Solves | Rejected Alternative & Why It Was Rejected |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Factory Method**<br>*(Creational)* | `TransactionFactory.create_transaction()` instantiates polymorphic `IncomeTransaction`, `ExpenseTransaction`, or `TransferTransaction` subclasses derived from `BaseTransaction`. | Encapsulates type-specific validation (e.g., overdraft checks on expenses, requiring `target_wallet_id` on transfers) and polymorphic balance calculation (`calculate_new_balance()`). | **Direct Constructor Calls with `if/elif/else` Chains in `TransactionService`**: Rejected because adding a new transaction type (such as `LoanRepaymentTransaction`) would require modifying `TransactionService` and controller routes, violating the Open-Closed Principle. |
| **2** | **Observer Pattern**<br>*(Behavioral)* | `TransactionService` maintains a list of `TransactionObserver` subscribers and notifies `BudgetAlertObserver` whenever a transaction is recorded. | Decouples core transaction persistence from secondary side-effects (evaluating monthly budget thresholds, persisting warning banners, and triggering `NotificationService` alerts). | **Hardcoding Budget Checks & Email Calls Directly Inside `record_transaction()`**: Rejected because it tightly couples Module 2 (Transactions) to Module 3 (Budgets) and external notification services, making unit testing and maintenance brittle. |
| **3** | **Strategy Pattern**<br>*(Behavioral)* | `ExportStrategy` interface with concrete strategies: `CsvExportStrategy`, `JsonExportStrategy`, and `MarkdownReportExportStrategy` used by `AnalyticsReportService`. | Allows switching statement export algorithms dynamically at runtime (`?format=csv`, `json`, `md`) without altering `AnalyticsReportService`. | **Monolithic `export_report(format)` Method with Conditional Formatting Logic**: Rejected because mixing CSV serialization, JSON formatting, and Markdown table generation inside one service class violates the Single Responsibility Principle. |
| **4** | **Adapter Pattern**<br>*(Structural)* | `CurrencyExchangeAdapter` implements `ExchangeRateProvider` and wraps `ExternalCurrencyGateway.fetch_forex_payload()`. | Translates nested third-party forex API JSON responses into the domain interface `convert(amount, from_currency, to_currency)` and enables offline mocking during TDD tests. | **Calling External Forex Gateway Directly in `TransactionService`**: Rejected because any change in the external API payload structure would break core domain logic and force real network calls during unit testing. |

### 2.1 UML Class Diagram
```mermaid
classDiagram
    class DatabaseRepository {
        +String db_path
        +init_db() void
        +create_user(username, email, password) Dict
        +create_wallet(user_id, name, type, balance) Dict
        +save_transaction(...) Dict
        +set_budget(...) Dict
        +create_savings_goal(...) Dict
    }

    class BaseTransaction {
        <<abstract>>
        +int wallet_id
        +float amount
        +String category
        +String tx_date
        +tx_type()* String
        +calculate_new_balance(current_balance)* float
    }

    class IncomeTransaction {
        +tx_type() String
        +calculate_new_balance(current_balance) float
    }

    class ExpenseTransaction {
        +tx_type() String
        +calculate_new_balance(current_balance) float
    }

    class TransferTransaction {
        +int target_wallet_id
        +tx_type() String
        +calculate_new_balance(current_balance) float
    }

    class TransactionFactory {
        +create_transaction(tx_type, wallet_id, amount, category, ...)$ BaseTransaction
    }

    class ExchangeRateProvider {
        <<interface>>
        +convert(amount, from_currency, to_currency)* float
    }

    class ExternalCurrencyGateway {
        +fetch_forex_payload(symbol) Dict
    }

    class CurrencyExchangeAdapter {
        -ExternalCurrencyGateway gateway
        +convert(amount, from_currency, to_currency) float
    }

    class TransactionObserver {
        <<interface>>
        +on_transaction_recorded(user_id, tx_record)* void
    }

    class BudgetAlertObserver {
        -DatabaseRepository repo
        -NotificationService notifier
        +on_transaction_recorded(user_id, tx_record) void
    }

    class TransactionService {
        -DatabaseRepository repo
        -ExchangeRateProvider exchange_adapter
        -List~TransactionObserver~ _observers
        +attach_observer(TransactionObserver) void
        +record_transaction(...) Dict
    }

    class ExportStrategy {
        <<interface>>
        +content_type()* String
        +export(transactions, summary)* String
    }

    class CsvExportStrategy {
        +export(transactions, summary) String
    }

    class JsonExportStrategy {
        +export(transactions, summary) String
    }

    class MarkdownReportExportStrategy {
        +export(transactions, summary) String
    }

    class AnalyticsReportService {
        -DatabaseRepository repo
        +get_financial_summary(user_id, month) Dict
        +export_statement(user_id, format_name) Dict
    }

    BaseTransaction <|-- IncomeTransaction
    BaseTransaction <|-- ExpenseTransaction
    BaseTransaction <|-- TransferTransaction
    TransactionFactory ..> BaseTransaction : instantiates
    TransactionService --> TransactionFactory : uses
    TransactionService --> ExchangeRateProvider : uses
    ExchangeRateProvider <|.. CurrencyExchangeAdapter
    CurrencyExchangeAdapter --> ExternalCurrencyGateway : adapts
    TransactionService o-- TransactionObserver : notifies
    TransactionObserver <|.. BudgetAlertObserver
    AnalyticsReportService --> ExportStrategy : delegates to
    ExportStrategy <|.. CsvExportStrategy
    ExportStrategy <|.. JsonExportStrategy
    ExportStrategy <|.. MarkdownReportExportStrategy
```

---

## 3. Software Testing (TDD, Mocks, Coverage & Selenium)

### 3.1 Test-Driven Development (TDD) Approach
All business rules in [`tests/test_unit_tdd.py`](file:///c:/Users/ASUS/Desktop/3-2/CSE%203206/LAB%206/tests/test_unit_tdd.py) were engineered using the **Red $\rightarrow$ Green $\rightarrow$ Refactor** cycle:
1. **Red:** Wrote failing PyTest tests asserting that overdraft expenses raise `ValueError("Insufficient wallet funds")`, transfers to the same wallet are rejected, and expenses crossing 80% and 100% of a category budget trigger `WARNING` and `EXCEEDED` alerts.
2. **Green:** Implemented `ExpenseTransaction.calculate_new_balance()`, `TransferTransaction.__post_init__()`, and `BudgetAlertObserver.on_transaction_recorded()`.
3. **Refactor:** Extracted shared database fixtures (`memory_repo`, `seeded_env`) and parameterized transaction tests with `@pytest.mark.parametrize`.

### 3.2 Mocking External Dependencies
In `TestExternalDependencyMocks` ([`tests/test_unit_tdd.py`](file:///c:/Users/ASUS/Desktop/3-2/CSE%203206/LAB%206/tests/test_unit_tdd.py#L168-L246)), three external dependencies are isolated using `unittest.mock.MagicMock`:
1. **External Forex Network API Mock:** `mock_gateway = MagicMock(spec=ExternalCurrencyGateway)` isolates `CurrencyExchangeAdapter` from live internet calls and verifies deterministic `USD -> BDT` conversion (`10 USD -> 1250 BDT`).
2. **Exchange Rate Provider Mock in TransactionService:** `mock_exchange.convert.return_value = 2400.0` verifies `TransactionService` calls the adapter once and debits the exact converted amount.
3. **Database & Notification Service Mocks in BudgetAlertObserver:** Both `DatabaseRepository` and `NotificationService` are mocked to verify `mock_repo.create_alert.assert_called_once()` and `mock_notifier.send_notification.assert_called_once()` when category spending hits 84%.

### 3.3 Test Coverage Summary
Executing `pytest tests/test_unit_tdd.py --cov=app --cov-report=term-missing` achieves **>90% statement coverage** across `app/database.py`, `app/patterns.py`, `app/services.py`, and `app/main.py`, covering all 5 modules, 4 design patterns, and FastAPI REST/UI routes.

---

## 4. Configuration Management (Git / GitHub Workflow & Merge Conflict Resolution)

### 4.1 Branch Naming Convention
We followed a strict prefix convention:
* `main` – Stable integration branch protected by CI.
* `feature/account-wallet` – Module 1 (User Auth & Wallets).
* `feature/transaction-engine` – Module 2 (Factory & Adapter patterns).
* `feature/budget-alerts` – Module 3 (Observer pattern & threshold alerts).
* `feature/goals-analytics` – Modules 4 & 5 (Savings goals & Strategy pattern exports).

### 4.2 Pull Requests & Code Review Workflow
* **PR #1 (Revised after Review Rejection):** Opened for `feature/budget-alerts`. Initial commit used a hardcoded `0.90` warning threshold and lacked negative budget limit validation. Reviewer requested changes (*"Reject/Revise: make threshold configurable with 0.80 default and validate positive monthly_limit"*). A fix commit (`fix(budget): enforce positive budget limit and configurable 80% warning threshold`) was pushed, re-reviewed, approved, and merged.
* **PR #2 (Accepted):** Opened for `feature/goals-analytics` with passing PyTest suite and 90%+ coverage; approved and merged into `main`.

### 4.3 Merge Conflict & Resolution Note
* **How the Conflict Occurred:** While `feature/budget-alerts` modified the default budget alert threshold configuration and category alert messaging in `app/patterns.py`, a concurrent hotfix on `main` updated the default threshold expression on the same lines.
* **How It Was Resolved:** Running `git merge feature/budget-alerts` raised a merge conflict in `app/patterns.py` marked by `<<<<<<< HEAD` and `>>>>>>> feature/budget-alerts`. We inspected both sides, retained the configurable `float(budget.get("alert_threshold", 0.80))` parameter from the feature branch while preserving the formatted percentage alert message from `main`, verified that all PyTest unit tests passed (`pytest`), and committed the resolution.

---

## 5. Self-Directed Learning: Learning Log & Reflection Essay (620 Words)

### 5.1 Learning Log
| Date / Session | Activity & Focus Area | Resource Used | Outcome |
| :--- | :--- | :--- | :--- |
| **Session 1 (2 hrs)** | Studied PyTest architecture, fixture scopes (`function` vs `module`), and dependency injection compared to standard `unittest`. | Official PyTest Documentation (`docs.pytest.org`) | Replaced boilerplate `setUp/tearDown` classes with reusable `@pytest.fixture` functions (`memory_repo`, `seeded_env`). |
| **Session 2 (2.5 hrs)** | Learned parameterized testing (`@pytest.mark.parametrize`) and `unittest.mock.MagicMock` integration in PyTest. | RealPython PyTest Guide & Python `unittest.mock` Docs | Implemented parameterized Factory Method tests and isolated external Forex Gateway & Notification services with mocks. |
| **Session 3 (2 hrs)** | Configured `pytest-cov` for branch/statement coverage and integrated FastAPI `TestClient` + headless Selenium fixtures. | FastAPI Testing Docs & `pytest-cov` ReadTheDocs | Achieved >90% code coverage and automated execution inside `.github/workflows/ci.yml`. |

---

### 5.2 Reflection Essay: Mastering PyTest for Test-Driven Development and Automated Coverage

#### Technical Decision and Comparison with Alternatives
For the self-directed learning requirement of CSE 3206, I selected **PyTest (combined with `pytest-cov` and FastAPI `TestClient`)** as my new software engineering tool. While we previously understood the conceptual foundations of testing and version control, I had not previously practiced PyTest's fixture-based dependency injection, parameterized test generation, and automated coverage enforcement in a full-stack application. Before choosing PyTest, I evaluated Python's built-in **`unittest` (xUnit-style)** framework as an alternative. I rejected `unittest` in favor of PyTest for three technical reasons: first, `unittest` requires verbose class hierarchies (`unittest.TestCase`) and repetitive `self.assertEqual()` calls, whereas PyTest uses plain `assert` statements with detailed AST introspection on failure; second, PyTest's modular `@pytest.fixture` system allows composing isolated database and API client environments (`memory_repo` $\rightarrow$ `seeded_env` $\rightarrow$ `api_client`) cleanly without deep inheritance; and third, `@pytest.mark.parametrize` eliminates duplicate test code when verifying multiple financial boundary conditions.

#### Challenges Encountered and How They Were Analyzed
Applying PyTest to a persistent multi-module financial application introduced three significant engineering challenges:
1. **In-Memory SQLite Connection Lifecycle:** Initially, when I passed `":memory:"` to `DatabaseRepository` inside a PyTest fixture, every call to `with self.get_connection()` opened and closed a *new* in-memory connection, causing tables created in `init_db()` to vanish immediately (`OperationalError: no such table: users`). By analyzing SQLite's memory connection lifecycle, I refactored `DatabaseRepository` to retain a single shared connection (`self._persistent_conn`) whenever `db_path == ":memory:"`, while still using file-based connections in production. This reduced the entire test suite execution time to under one second.
2. **Isolating Side-Effects in the Observer Pattern:** Testing `BudgetAlertObserver` was tricky because every expense transaction normally queries the database and triggers external notifications. Using `MagicMock(spec=ExternalCurrencyGateway)` and mocking `NotificationService`, I learned how to verify behavioral interactions (`assert_called_once_with`) rather than just state mutations.
3. **Coordinating Live Servers for Selenium E2E Tests:** Running Selenium against FastAPI required starting Uvicorn in a background daemon thread on an ephemeral OS port (`scope="module"` fixture) and polling the socket before launching headless Chrome so tests never failed due to race conditions.

#### Honest Evaluation of Learning Resources
I relied on three primary learning resources:
* **Official PyTest Documentation (`docs.pytest.org`):** Highly authoritative and comprehensive on fixture scopes and parametrization, though some advanced sections on plugin hooks were overly dense for beginners.
* **FastAPI Testing Documentation:** Exceptionally clear and practical; it immediately showed how `Starlette/FastAPI TestClient` pairs with PyTest fixtures.
* **AI Coding Assistants & StackOverflow:** Useful for diagnosing the SQLite `:memory:` connection-closing pitfall, though I had to verify every suggestion against official SQLite and PyTest docs to ensure thread safety (`check_same_thread=False`).

#### Future Plan for the Next Skill to Learn
Building FinTrack revealed that while PyTest and GitHub Actions verify code correctness, deploying the application reproducibly across machines and securing multi-user financial data remain open challenges. Additionally, on cutting-edge Python releases (such as Python 3.14), pre-built binary wheels for compiled dependencies sometimes lag behind stable container images. Therefore, my next concrete learning goal is **Docker Containerization combined with OAuth2/JWT Authentication and Property-Based Testing (`Hypothesis`)**. First, I plan to containerize FinTrack and a PostgreSQL database using `Dockerfile` and `docker-compose.yml` so the exact runtime environment is identical across local machines and GitHub Actions CI. Second, I will extend my PyTest suite using the **Hypothesis** library to automatically generate thousands of randomized floating-point currency and transaction sequences to uncover subtle rounding or concurrency bugs in financial calculations.
