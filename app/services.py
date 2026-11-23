"""
Application Services for all 5 Functional Modules of FinTrack:
1. AccountWalletService  - User authentication & multi-wallet account management
2. TransactionService    - Income/Expense/Transfer engine with Factory, Adapter & Observer patterns
3. BudgetService         - Category budget management & threshold calculation
4. SavingsGoalService    - Savings goal progress & fund allocation
5. AnalyticsReportService - Cash-flow aggregation & Strategy-based statement exports
"""

from datetime import datetime
from typing import Dict, List, Optional, Any

from app.database import DatabaseRepository
from app.patterns import (
    TransactionFactory,
    ExchangeRateProvider,
    CurrencyExchangeAdapter,
    TransactionObserver,
    ExportStrategy,
    CsvExportStrategy,
    JsonExportStrategy,
    MarkdownReportExportStrategy,
)


# ==============================================================================
# MODULE 1: User & Wallet Management Service
# ==============================================================================
class AccountWalletService:
    """Manages users and their multiple wallets (Cash, Bank, Mobile Wallet)."""

    def __init__(self, repo: DatabaseRepository):
        self.repo = repo

    def register_user(self, username: str, email: str, password: str) -> Dict[str, Any]:
        return self.repo.create_user(username=username, email=email, password=password)

    def login_user(self, username: str, password: str) -> Dict[str, Any]:
        user = self.repo.authenticate_user(username=username, password=password)
        if not user:
            raise ValueError("Invalid username or password")
        return user

    def create_wallet(
        self,
        user_id: int,
        name: str,
        wallet_type: str,
        initial_balance: float = 0.0,
        currency: str = "BDT",
    ) -> Dict[str, Any]:
        if not name or not name.strip():
            raise ValueError("Wallet name cannot be empty")
        return self.repo.create_wallet(
            user_id=user_id,
            name=name.strip(),
            wallet_type=wallet_type.strip().upper(),
            initial_balance=initial_balance,
            currency=currency.strip().upper(),
        )

    def get_user_wallets(self, user_id: int) -> List[Dict[str, Any]]:
        return self.repo.list_wallets(user_id=user_id)

    def get_total_balance(self, user_id: int) -> float:
        wallets = self.repo.list_wallets(user_id=user_id)
        return round(sum(float(w["balance"]) for w in wallets), 2)


# ==============================================================================
# MODULE 2: Income & Expense Transaction Engine
# ==============================================================================
class TransactionService:
    """
    Core Transaction Engine integrating:
    - Factory Method Pattern (TransactionFactory)
    - Adapter Pattern (ExchangeRateProvider / CurrencyExchangeAdapter)
    - Observer Pattern (TransactionObserver list)
    """

    def __init__(
        self,
        repo: DatabaseRepository,
        exchange_adapter: Optional[ExchangeRateProvider] = None,
    ):
        self.repo = repo
        self.exchange_adapter = exchange_adapter or CurrencyExchangeAdapter()
        self._observers: List[TransactionObserver] = []

    def attach_observer(self, observer: TransactionObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach_observer(self, observer: TransactionObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify_observers(self, user_id: int, tx_record: Dict[str, Any]) -> None:
        for observer in self._observers:
            observer.on_transaction_recorded(user_id=user_id, tx_record=tx_record)

    def record_transaction(
        self,
        wallet_id: int,
        tx_type: str,
        amount: float,
        category: str,
        description: str = "",
        tx_date: Optional[str] = None,
        currency: str = "BDT",
        target_wallet_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        wallet = self.repo.get_wallet(wallet_id)
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} does not exist")

        date_str = tx_date or datetime.now().strftime("%Y-%m-%d")
        wallet_currency = wallet.get("currency", "BDT")

        converted_amount = self.exchange_adapter.convert(
            amount=amount, from_currency=currency, to_currency=wallet_currency
        )

        domain_tx = TransactionFactory.create_transaction(
            tx_type=tx_type,
            wallet_id=wallet_id,
            amount=converted_amount,
            category=category,
            description=description,
            tx_date=date_str,
            currency=currency.upper(),
            original_amount=amount,
            target_wallet_id=target_wallet_id,
        )

        new_balance = domain_tx.calculate_new_balance(float(wallet["balance"]))
        self.repo.update_wallet_balance(wallet_id, new_balance)

        if domain_tx.tx_type == "TRANSFER" and target_wallet_id:
            target_wallet = self.repo.get_wallet(target_wallet_id)
            if not target_wallet:
                raise ValueError(f"Target wallet {target_wallet_id} does not exist")
            target_new_balance = round(float(target_wallet["balance"]) + converted_amount, 2)
            self.repo.update_wallet_balance(target_wallet_id, target_new_balance)

        tx_record = self.repo.save_transaction(
            wallet_id=wallet_id,
            tx_type=domain_tx.tx_type,
            category=domain_tx.category,
            amount=domain_tx.amount,
            original_amount=domain_tx.original_amount or amount,
            currency=domain_tx.currency,
            description=domain_tx.description,
            tx_date=domain_tx.tx_date,
            target_wallet_id=domain_tx.target_wallet_id,
        )

        self.notify_observers(user_id=int(wallet["user_id"]), tx_record=tx_record)
        return tx_record

    def list_transactions(
        self,
        wallet_id: Optional[int] = None,
        category: Optional[str] = None,
        month: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return self.repo.list_transactions(wallet_id=wallet_id, category=category, month=month)


# ==============================================================================
# MODULE 3: Budgeting & Threshold Alert Service
# ==============================================================================
class BudgetService:
    """Manages monthly category budgets and calculates real-time utilization status."""

    def __init__(self, repo: DatabaseRepository):
        self.repo = repo

    def set_category_budget(
        self,
        user_id: int,
        category: str,
        monthly_limit: float,
        month: str,
        alert_threshold: float = 0.80,
    ) -> Dict[str, Any]:
        return self.repo.set_budget(
            user_id=user_id,
            category=category.strip(),
            monthly_limit=monthly_limit,
            month=month.strip(),
            alert_threshold=alert_threshold,
        )

    def get_budget_status(self, user_id: int, month: Optional[str] = None) -> List[Dict[str, Any]]:
        budgets = self.repo.list_budgets(user_id=user_id, month=month)
        statuses = []
        for b in budgets:
            spent = self.repo.get_category_spent(
                user_id=user_id, category=b["category"], month=b["month"]
            )
            limit_amt = float(b["monthly_limit"])
            ratio = round((spent / limit_amt) * 100, 1) if limit_amt > 0 else 0.0
            threshold_pct = float(b["alert_threshold"]) * 100

            if ratio >= 100.0:
                state = "EXCEEDED"
            elif ratio >= threshold_pct:
                state = "WARNING"
            else:
                state = "OK"

            statuses.append(
                {
                    **b,
                    "spent": spent,
                    "remaining": round(max(0.0, limit_amt - spent), 2),
                    "usage_percentage": ratio,
                    "status": state,
                }
            )
        return statuses

    def get_alerts(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        return self.repo.list_alerts(user_id=user_id)


# ==============================================================================
# MODULE 4: Savings Goals & Debt Tracker Service
# ==============================================================================
class SavingsGoalService:
    """Manages financial targets, fund contributions from wallets, and progress metrics."""

    def __init__(self, repo: DatabaseRepository):
        self.repo = repo

    def create_goal(
        self,
        user_id: int,
        title: str,
        target_amount: float,
        deadline: str,
        current_amount: float = 0.0,
    ) -> Dict[str, Any]:
        if not title or not title.strip():
            raise ValueError("Goal title cannot be empty")
        goal = self.repo.create_savings_goal(
            user_id=user_id,
            title=title.strip(),
            target_amount=target_amount,
            deadline=deadline,
            current_amount=current_amount,
        )
        return self._enrich_goal(goal)

    def contribute_to_goal(
        self, goal_id: int, amount: float, wallet_id: Optional[int] = None
    ) -> Dict[str, Any]:
        if amount <= 0:
            raise ValueError("Contribution amount must be positive")
        goal = self.repo.get_savings_goal(goal_id)
        if not goal:
            raise ValueError(f"Savings goal {goal_id} does not exist")

        if wallet_id is not None:
            wallet = self.repo.get_wallet(wallet_id)
            if not wallet:
                raise ValueError(f"Wallet {wallet_id} does not exist")
            if float(wallet["balance"]) < amount:
                raise ValueError("Insufficient wallet balance for savings goal contribution")
            self.repo.update_wallet_balance(wallet_id, float(wallet["balance"]) - amount)
            self.repo.save_transaction(
                wallet_id=wallet_id,
                tx_type="EXPENSE",
                category="Savings",
                amount=amount,
                original_amount=amount,
                currency=wallet.get("currency", "BDT"),
                description=f"Contribution to goal: {goal['title']}",
                tx_date=datetime.now().strftime("%Y-%m-%d"),
            )

        new_total = float(goal["current_amount"]) + amount
        updated = self.repo.update_savings_goal_amount(goal_id, new_total)
        return self._enrich_goal(updated)

    def list_goals(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        goals = self.repo.list_savings_goals(user_id=user_id)
        return [self._enrich_goal(g) for g in goals]

    @staticmethod
    def _enrich_goal(goal: Dict[str, Any]) -> Dict[str, Any]:
        target = float(goal["target_amount"])
        current = float(goal["current_amount"])
        progress_pct = round(min(100.0, (current / target) * 100.0), 1) if target > 0 else 0.0
        remaining = round(max(0.0, target - current), 2)
        return {
            **goal,
            "progress_percentage": progress_pct,
            "remaining_amount": remaining,
        }


# ==============================================================================
# MODULE 5: Analytics, Reporting & Data Export Service
# ==============================================================================
class AnalyticsReportService:
    """
    Aggregates cash-flow summaries, category breakdowns, and delegates statement
    generation to interchangeable ExportStrategy implementations (Strategy Pattern).
    """

    _STRATEGIES: Dict[str, ExportStrategy] = {
        "csv": CsvExportStrategy(),
        "json": JsonExportStrategy(),
        "md": MarkdownReportExportStrategy(),
        "markdown": MarkdownReportExportStrategy(),
    }

    def __init__(self, repo: DatabaseRepository):
        self.repo = repo

    def get_financial_summary(
        self, user_id: int, month: Optional[str] = None
    ) -> Dict[str, Any]:
        wallets = self.repo.list_wallets(user_id=user_id)
        wallet_ids = {int(w["id"]) for w in wallets}
        total_wallet_balance = round(sum(float(w["balance"]) for w in wallets), 2)

        all_txs = self.repo.list_transactions(month=month)
        user_txs = [tx for tx in all_txs if int(tx["wallet_id"]) in wallet_ids]

        total_income = round(
            sum(float(tx["amount"]) for tx in user_txs if tx["tx_type"] == "INCOME"), 2
        )
        total_expense = round(
            sum(float(tx["amount"]) for tx in user_txs if tx["tx_type"] == "EXPENSE"), 2
        )
        net_savings = round(total_income - total_expense, 2)

        category_breakdown: Dict[str, float] = {}
        for tx in user_txs:
            if tx["tx_type"] == "EXPENSE":
                cat = tx["category"]
                category_breakdown[cat] = round(
                    category_breakdown.get(cat, 0.0) + float(tx["amount"]), 2
                )

        return {
            "user_id": user_id,
            "month": month or "ALL",
            "total_wallet_balance": total_wallet_balance,
            "total_income": total_income,
            "total_expense": total_expense,
            "net_savings": net_savings,
            "transaction_count": len(user_txs),
            "expense_by_category": category_breakdown,
        }

    def export_statement(
        self,
        user_id: int,
        format_name: str = "csv",
        month: Optional[str] = None,
        custom_strategy: Optional[ExportStrategy] = None,
    ) -> Dict[str, str]:
        strategy = custom_strategy or self._STRATEGIES.get(format_name.strip().lower())
        if not strategy:
            raise ValueError(
                f"Unsupported export format '{format_name}'. Supported: {list(self._STRATEGIES.keys())}"
            )

        wallets = self.repo.list_wallets(user_id=user_id)
        wallet_ids = {int(w["id"]) for w in wallets}
        all_txs = self.repo.list_transactions(month=month)
        user_txs = [tx for tx in all_txs if int(tx["wallet_id"]) in wallet_ids]
        summary = self.get_financial_summary(user_id=user_id, month=month)

        content = strategy.export(transactions=user_txs, summary=summary)
        return {
            "format": format_name.lower(),
            "content_type": strategy.content_type,
            "content": content,
        }
