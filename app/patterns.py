"""
GoF Design Patterns Implementation for FinTrack:
1. Factory Method Pattern (Creational): TransactionFactory creates domain transaction objects.
2. Observer Pattern (Behavioral): TransactionObserver & BudgetAlertObserver decouple side-effects.
3. Strategy Pattern (Behavioral): ExportStrategy switches between CSV, JSON, and Markdown/PDF reports.
4. Adapter Pattern (Structural): CurrencyExchangeAdapter adapts external currency API rates.
"""

from abc import ABC, abstractmethod
import csv
import io
import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Any


# ==============================================================================
# 1. CREATIONAL PATTERN: Factory Method Pattern
# ==============================================================================
@dataclass
class BaseTransaction(ABC):
    """Abstract Product for financial transactions."""

    wallet_id: int
    amount: float
    category: str
    description: str
    tx_date: str
    currency: str = "BDT"
    original_amount: Optional[float] = None
    target_wallet_id: Optional[int] = None

    def __post_init__(self):
        if self.amount <= 0:
            raise ValueError("Transaction amount must be strictly positive")
        if not self.category or not self.category.strip():
            raise ValueError("Transaction category is required")
        if self.original_amount is None:
            self.original_amount = self.amount

    @property
    @abstractmethod
    def tx_type(self) -> str:
        """Return canonical transaction type identifier."""

    @abstractmethod
    def calculate_new_balance(self, current_balance: float) -> float:
        """Compute updated wallet balance after applying this transaction."""


class IncomeTransaction(BaseTransaction):
    """Concrete Product representing an income deposit."""

    @property
    def tx_type(self) -> str:
        return "INCOME"

    def calculate_new_balance(self, current_balance: float) -> float:
        return round(current_balance + self.amount, 2)


class ExpenseTransaction(BaseTransaction):
    """Concrete Product representing an expense debit."""

    @property
    def tx_type(self) -> str:
        return "EXPENSE"

    def calculate_new_balance(self, current_balance: float) -> float:
        if self.amount > current_balance:
            raise ValueError(
                f"Insufficient wallet funds: cannot spend {self.amount} from balance {current_balance}"
            )
        return round(current_balance - self.amount, 2)


class TransferTransaction(BaseTransaction):
    """Concrete Product representing a wallet-to-wallet transfer."""

    def __post_init__(self):
        super().__post_init__()
        if not self.target_wallet_id:
            raise ValueError("TransferTransaction requires a target_wallet_id")
        if self.target_wallet_id == self.wallet_id:
            raise ValueError("Cannot transfer funds to the same wallet")

    @property
    def tx_type(self) -> str:
        return "TRANSFER"

    def calculate_new_balance(self, current_balance: float) -> float:
        if self.amount > current_balance:
            raise ValueError(
                f"Insufficient wallet funds for transfer: needed {self.amount}, available {current_balance}"
            )
        return round(current_balance - self.amount, 2)


class TransactionFactory:
    """
    Factory Method Class (Creational Pattern).
    Problem solved: Encapsulates polymorphic creation and validation rules for
    INCOME, EXPENSE, and TRANSFER transactions without polluting service layer with if/else branches.
    Rejected alternative: Direct instantiation with scattered conditional blocks inside controllers.
    """

    _REGISTRY = {
        "INCOME": IncomeTransaction,
        "EXPENSE": ExpenseTransaction,
        "TRANSFER": TransferTransaction,
    }

    @classmethod
    def create_transaction(
        cls,
        tx_type: str,
        wallet_id: int,
        amount: float,
        category: str,
        description: str,
        tx_date: str,
        currency: str = "BDT",
        original_amount: Optional[float] = None,
        target_wallet_id: Optional[int] = None,
    ) -> BaseTransaction:
        normalized = (tx_type or "").strip().upper()
        tx_cls = cls._REGISTRY.get(normalized)
        if not tx_cls:
            raise ValueError(
                f"Unsupported transaction type '{tx_type}'. Allowed: {list(cls._REGISTRY.keys())}"
            )
        return tx_cls(
            wallet_id=wallet_id,
            amount=amount,
            category=category,
            description=description,
            tx_date=tx_date,
            currency=currency,
            original_amount=original_amount,
            target_wallet_id=target_wallet_id,
        )


# ==============================================================================
# 2. STRUCTURAL PATTERN: Adapter Pattern (Currency Exchange Integration)
# ==============================================================================
class ExchangeRateProvider(ABC):
    """Target interface expected by FinTrack domain services."""

    @abstractmethod
    def convert(self, amount: float, from_currency: str, to_currency: str = "BDT") -> float:
        """Convert monetary amount between currencies."""


class ExternalCurrencyGateway:
    """
    Adaptee: Simulates a third-party forex data provider (or live HTTP client)
    that returns nested rate dictionaries in USD base.
    """

    DEFAULT_RATES_TO_BDT = {
        "BDT": 1.0,
        "USD": 120.0,
        "EUR": 130.0,
        "GBP": 152.0,
        "INR": 1.43,
    }

    def fetch_forex_payload(self, symbol: str) -> Dict[str, Any]:
        symbol_up = symbol.upper()
        if symbol_up not in self.DEFAULT_RATES_TO_BDT:
            raise KeyError(f"Currency symbol '{symbol}' not supported by gateway")
        return {
            "status": 200,
            "data": {
                "base": symbol_up,
                "quote": "BDT",
                "exchange_rate": self.DEFAULT_RATES_TO_BDT[symbol_up],
            },
        }


class CurrencyExchangeAdapter(ExchangeRateProvider):
    """
    Adapter Class (Structural Pattern).
    Problem solved: Translates incompatible third-party forex gateway responses into
    the clean ExchangeRateProvider.convert() interface and allows easy mocking in unit tests.
    Rejected alternative: Hardcoding third-party payload parsing inside TransactionService.
    """

    def __init__(self, external_gateway: Optional[ExternalCurrencyGateway] = None):
        self.gateway = external_gateway or ExternalCurrencyGateway()

    def convert(self, amount: float, from_currency: str, to_currency: str = "BDT") -> float:
        if amount < 0:
            raise ValueError("Cannot convert negative currency amount")
        from_curr = from_currency.strip().upper()
        to_curr = to_currency.strip().upper()
        if from_curr == to_curr:
            return round(amount, 2)

        from_payload = self.gateway.fetch_forex_payload(from_curr)
        to_payload = self.gateway.fetch_forex_payload(to_curr)

        rate_from_in_bdt = float(from_payload["data"]["exchange_rate"])
        rate_to_in_bdt = float(to_payload["data"]["exchange_rate"])

        amount_in_bdt = amount * rate_from_in_bdt
        converted = amount_in_bdt / rate_to_in_bdt
        return round(converted, 2)


# ==============================================================================
# 3. BEHAVIORAL PATTERN: Observer Pattern (Event-Driven Budget & Goal Alerts)
# ==============================================================================
class NotificationService(ABC):
    """External notification port (easily mocked in TDD unit tests)."""

    @abstractmethod
    def send_notification(self, user_id: int, subject: str, body: str) -> bool:
        """Dispatch alert via email/push/webhook."""


class ConsoleNotificationService(NotificationService):
    """Default concrete notification service storing dispatched messages in memory."""

    def __init__(self):
        self.sent_messages: List[Dict[str, Any]] = []

    def send_notification(self, user_id: int, subject: str, body: str) -> bool:
        self.sent_messages.append({"user_id": user_id, "subject": subject, "body": body})
        return True


class TransactionObserver(ABC):
    """Observer interface notified whenever a transaction is recorded."""

    @abstractmethod
    def on_transaction_recorded(self, user_id: int, tx_record: Dict[str, Any]) -> None:
        """React to a newly persisted transaction."""


class BudgetAlertObserver(TransactionObserver):
    """
    Concrete Observer (Behavioral Pattern).
    Checks monthly category spending against user's budget threshold (e.g., 80% WARNING, 100% EXCEEDED).
    """

    def __init__(self, repo, notifier: Optional[NotificationService] = None):
        self.repo = repo
        self.notifier = notifier or ConsoleNotificationService()

    def on_transaction_recorded(self, user_id: int, tx_record: Dict[str, Any]) -> None:
        if tx_record.get("tx_type") != "EXPENSE":
            return

        category = tx_record["category"]
        tx_date = tx_record["tx_date"]
        month = tx_date[:7]

        budget = self.repo.get_budget(user_id=user_id, category=category, month=month)
        if not budget:
            return

        spent = self.repo.get_category_spent(user_id=user_id, category=category, month=month)
        limit_amt = float(budget["monthly_limit"])
        threshold = float(budget.get("alert_threshold", 0.80))
        ratio = spent / limit_amt if limit_amt > 0 else 0.0

        if ratio >= 1.0:
            level = "EXCEEDED"
            msg = (
                f"Budget EXCEEDED for {category} ({month}): "
                f"Spent {spent:.2f} BDT of {limit_amt:.2f} BDT ({ratio * 100:.1f}%)"
            )
            self.repo.create_alert(user_id, category, month, level, msg)
            self.notifier.send_notification(user_id, f"[{level}] {category} Budget Alert", msg)
        elif ratio >= threshold:
            level = "WARNING"
            msg = (
                f"Budget WARNING for {category} ({month}): "
                f"Spent {spent:.2f} BDT of {limit_amt:.2f} BDT ({ratio * 100:.1f}%)"
            )
            self.repo.create_alert(user_id, category, month, level, msg)
            self.notifier.send_notification(user_id, f"[{level}] {category} Budget Alert", msg)


# ==============================================================================
# 4. BEHAVIORAL PATTERN: Strategy Pattern (Interchangeable Report Exporters)
# ==============================================================================
class ExportStrategy(ABC):
    """
    Strategy Interface (Behavioral Pattern).
    Problem solved: Enables exporting financial statements in CSV, JSON, or HTML/Summary
    formats at runtime without modifying AnalyticsService (Open-Closed Principle).
    Rejected alternative: Monolithic export_report(format_type) method with switch/if-elif chains.
    """

    @property
    @abstractmethod
    def content_type(self) -> str:
        """MIME content type for HTTP export response."""

    @abstractmethod
    def export(self, transactions: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
        """Serialize transactions and summary into the target format."""


class CsvExportStrategy(ExportStrategy):
    """Concrete Strategy for RFC-4180 CSV spreadsheet export."""

    @property
    def content_type(self) -> str:
        return "text/csv"

    def export(self, transactions: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
        output = io.StringIO()
        fieldnames = ["id", "tx_date", "tx_type", "category", "amount", "currency", "description"]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for tx in transactions:
            writer.writerow(tx)
        return output.getvalue()


class JsonExportStrategy(ExportStrategy):
    """Concrete Strategy for structured JSON financial export."""

    @property
    def content_type(self) -> str:
        return "application/json"

    def export(self, transactions: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
        payload = {
            "report_summary": summary,
            "transaction_count": len(transactions),
            "transactions": transactions,
        }
        return json.dumps(payload, indent=2)


class MarkdownReportExportStrategy(ExportStrategy):
    """Concrete Strategy for human-readable executive financial report."""

    @property
    def content_type(self) -> str:
        return "text/markdown"

    def export(self, transactions: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
        lines = [
            "# FinTrack Financial Statement",
            f"- **Total Income:** {summary.get('total_income', 0.0):.2f} BDT",
            f"- **Total Expense:** {summary.get('total_expense', 0.0):.2f} BDT",
            f"- **Net Savings:** {summary.get('net_savings', 0.0):.2f} BDT",
            "",
            "## Transactions",
            "| Date | Type | Category | Amount (BDT) | Description |",
            "| :--- | :--- | :--- | ---: | :--- |",
        ]
        for tx in transactions:
            lines.append(
                f"| {tx.get('tx_date')} | {tx.get('tx_type')} | {tx.get('category')} | "
                f"{float(tx.get('amount', 0)):.2f} | {tx.get('description', '')} |"
            )
        return "\n".join(lines)
