"""
FastAPI Web Application & REST API for FinTrack: Personal Finance & Budget Management System.
Exposes interactive Swagger/OpenAPI documentation (/docs) and a responsive dashboard UI (/).
"""

import os
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Form, Query
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, Field

from app.database import DatabaseRepository
from app.patterns import BudgetAlertObserver, CurrencyExchangeAdapter
from app.services import (
    AccountWalletService,
    TransactionService,
    BudgetService,
    SavingsGoalService,
    AnalyticsReportService,
)


# ==============================================================================
# Pydantic Schemas for OpenAPI / Swagger Contract Validation
# ==============================================================================
class UserCreateSchema(BaseModel):
    username: str = Field(..., min_length=3, examples=["tausif"])
    email: str = Field(..., examples=["tausif@ruet.ac.bd"])
    password: str = Field(..., min_length=4, examples=["secret123"])


class WalletCreateSchema(BaseModel):
    user_id: int = Field(default=1)
    name: str = Field(..., min_length=1, examples=["Dutch-Bangla Bank"])
    wallet_type: str = Field(default="BANK", examples=["CASH", "BANK", "MOBILE_WALLET"])
    initial_balance: float = Field(default=0.0, ge=0.0, examples=[15000.0])
    currency: str = Field(default="BDT", examples=["BDT"])


class TransactionCreateSchema(BaseModel):
    wallet_id: int = Field(..., examples=[1])
    tx_type: str = Field(..., examples=["INCOME", "EXPENSE", "TRANSFER"])
    amount: float = Field(..., gt=0.0, examples=[1200.0])
    category: str = Field(..., min_length=1, examples=["Food"])
    description: str = Field(default="", examples=["Dinner at restaurant"])
    tx_date: Optional[str] = Field(default=None, examples=["2026-11-24"])
    currency: str = Field(default="BDT", examples=["BDT", "USD"])
    target_wallet_id: Optional[int] = Field(default=None)


class BudgetCreateSchema(BaseModel):
    user_id: int = Field(default=1)
    category: str = Field(..., min_length=1, examples=["Food"])
    monthly_limit: float = Field(..., gt=0.0, examples=[5000.0])
    month: str = Field(default="2026-11", examples=["2026-11"])
    alert_threshold: float = Field(default=0.80, gt=0.0, le=1.0, examples=[0.80])


class SavingsGoalCreateSchema(BaseModel):
    user_id: int = Field(default=1)
    title: str = Field(..., min_length=1, examples=["Emergency Fund"])
    target_amount: float = Field(..., gt=0.0, examples=[50000.0])
    deadline: str = Field(..., examples=["2027-06-30"])
    current_amount: float = Field(default=0.0, ge=0.0)


class GoalContributeSchema(BaseModel):
    amount: float = Field(..., gt=0.0, examples=[2500.0])
    wallet_id: Optional[int] = Field(default=None, examples=[1])


# ==============================================================================
# Application Factory
# ==============================================================================
def create_app(db_path: Optional[str] = None) -> FastAPI:
    resolved_db = db_path or os.environ.get("FINTRACK_DB", "fintrack.db")
    repo = DatabaseRepository(resolved_db)

    account_service = AccountWalletService(repo)
    exchange_adapter = CurrencyExchangeAdapter()
    tx_service = TransactionService(repo, exchange_adapter=exchange_adapter)
    budget_observer = BudgetAlertObserver(repo)
    tx_service.attach_observer(budget_observer)

    budget_service = BudgetService(repo)
    goal_service = SavingsGoalService(repo)
    analytics_service = AnalyticsReportService(repo)

    # Seed default demo user if none exists
    if not repo.get_user(1):
        try:
            repo.create_user("demo_student", "student@ruet.ac.bd", "ruet22")
        except Exception:
            pass

    app = FastAPI(
        title="FinTrack - Personal Finance & Budget Management System",
        description=(
            "CSE 3206 Software Engineering Sessional Project implementing 5 modules, "
            "4 GoF Design Patterns (Factory Method, Observer, Strategy, Adapter), "
            "persistent SQLite storage, and TDD-verified business logic."
        ),
        version="1.0.0",
    )

    app.state.repo = repo
    app.state.account_service = account_service
    app.state.tx_service = tx_service
    app.state.budget_service = budget_service
    app.state.goal_service = goal_service
    app.state.analytics_service = analytics_service

    templates_dir = os.path.join(os.path.dirname(__file__), "templates")
    jinja_env = Environment(loader=FileSystemLoader(templates_dir), autoescape=True)

    # ------------------------------------------------------------------
    # Web Dashboard UI Endpoints (for Live Demo & Selenium E2E Tests)
    # ------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard(request: Request, month: Optional[str] = None):
        current_month = month or datetime.now().strftime("%Y-%m")
        user_id = 1
        wallets = account_service.get_user_wallets(user_id)
        transactions = tx_service.list_transactions()
        budgets = budget_service.get_budget_status(user_id, month=current_month)
        alerts = budget_service.get_alerts(user_id)
        goals = goal_service.list_goals(user_id)
        summary = analytics_service.get_financial_summary(user_id)

        template = jinja_env.get_template("dashboard.html")
        html_content = template.render(
            user=repo.get_user(user_id),
            current_month=current_month,
            wallets=wallets,
            transactions=transactions[:20],
            budgets=budgets,
            alerts=alerts[:5],
            goals=goals,
            summary=summary,
        )
        return HTMLResponse(content=html_content)

    @app.post("/ui/wallets", include_in_schema=False)
    def ui_create_wallet(
        name: str = Form(...),
        wallet_type: str = Form("CASH"),
        initial_balance: float = Form(0.0),
        currency: str = Form("BDT"),
    ):
        account_service.create_wallet(
            user_id=1,
            name=name,
            wallet_type=wallet_type,
            initial_balance=initial_balance,
            currency=currency,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/ui/transactions", include_in_schema=False)
    def ui_create_transaction(
        wallet_id: int = Form(...),
        tx_type: str = Form(...),
        amount: float = Form(...),
        category: str = Form(...),
        description: str = Form(""),
        currency: str = Form("BDT"),
        tx_date: Optional[str] = Form(None),
    ):
        date_val = tx_date if tx_date and tx_date.strip() else datetime.now().strftime("%Y-%m-%d")
        tx_service.record_transaction(
            wallet_id=wallet_id,
            tx_type=tx_type,
            amount=amount,
            category=category,
            description=description,
            currency=currency,
            tx_date=date_val,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/ui/budgets", include_in_schema=False)
    def ui_set_budget(
        category: str = Form(...),
        monthly_limit: float = Form(...),
        month: str = Form(...),
        alert_threshold: float = Form(0.80),
    ):
        budget_service.set_category_budget(
            user_id=1,
            category=category,
            monthly_limit=monthly_limit,
            month=month,
            alert_threshold=alert_threshold,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/ui/goals", include_in_schema=False)
    def ui_create_goal(
        title: str = Form(...),
        target_amount: float = Form(...),
        deadline: str = Form(...),
        current_amount: float = Form(0.0),
    ):
        goal_service.create_goal(
            user_id=1,
            title=title,
            target_amount=target_amount,
            deadline=deadline,
            current_amount=current_amount,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/ui/goals/{goal_id}/contribute", include_in_schema=False)
    def ui_contribute_goal(
        goal_id: int,
        amount: float = Form(...),
        wallet_id: Optional[int] = Form(None),
    ):
        goal_service.contribute_to_goal(goal_id=goal_id, amount=amount, wallet_id=wallet_id)
        return RedirectResponse(url="/", status_code=303)

    # ------------------------------------------------------------------
    # REST API Endpoints (Documented with OpenAPI / Swagger)
    # ------------------------------------------------------------------
    @app.post("/api/users", tags=["Module 1: Users & Wallets"], status_code=201)
    def api_register_user(payload: UserCreateSchema):
        try:
            return account_service.register_user(
                username=payload.username, email=payload.email, password=payload.password
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/wallets", tags=["Module 1: Users & Wallets"], status_code=201)
    def api_create_wallet(payload: WalletCreateSchema):
        try:
            return account_service.create_wallet(
                user_id=payload.user_id,
                name=payload.name,
                wallet_type=payload.wallet_type,
                initial_balance=payload.initial_balance,
                currency=payload.currency,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/wallets", tags=["Module 1: Users & Wallets"])
    def api_list_wallets(user_id: int = Query(default=1)):
        return account_service.get_user_wallets(user_id=user_id)

    @app.post("/api/transactions", tags=["Module 2: Transaction Engine"], status_code=201)
    def api_record_transaction(payload: TransactionCreateSchema):
        try:
            return tx_service.record_transaction(
                wallet_id=payload.wallet_id,
                tx_type=payload.tx_type,
                amount=payload.amount,
                category=payload.category,
                description=payload.description,
                tx_date=payload.tx_date,
                currency=payload.currency,
                target_wallet_id=payload.target_wallet_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/transactions", tags=["Module 2: Transaction Engine"])
    def api_list_transactions(
        wallet_id: Optional[int] = None,
        category: Optional[str] = None,
        month: Optional[str] = None,
    ):
        return tx_service.list_transactions(wallet_id=wallet_id, category=category, month=month)

    @app.post("/api/budgets", tags=["Module 3: Budgets & Alerts"], status_code=201)
    def api_set_budget(payload: BudgetCreateSchema):
        try:
            return budget_service.set_category_budget(
                user_id=payload.user_id,
                category=payload.category,
                monthly_limit=payload.monthly_limit,
                month=payload.month,
                alert_threshold=payload.alert_threshold,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/budgets", tags=["Module 3: Budgets & Alerts"])
    def api_get_budgets(user_id: int = 1, month: Optional[str] = None):
        return budget_service.get_budget_status(user_id=user_id, month=month)

    @app.get("/api/alerts", tags=["Module 3: Budgets & Alerts"])
    def api_get_alerts(user_id: int = 1):
        return budget_service.get_alerts(user_id=user_id)

    @app.post("/api/goals", tags=["Module 4: Savings Goals"], status_code=201)
    def api_create_goal(payload: SavingsGoalCreateSchema):
        try:
            return goal_service.create_goal(
                user_id=payload.user_id,
                title=payload.title,
                target_amount=payload.target_amount,
                deadline=payload.deadline,
                current_amount=payload.current_amount,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/goals/{goal_id}/contribute", tags=["Module 4: Savings Goals"])
    def api_contribute_goal(goal_id: int, payload: GoalContributeSchema):
        try:
            return goal_service.contribute_to_goal(
                goal_id=goal_id, amount=payload.amount, wallet_id=payload.wallet_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/goals", tags=["Module 4: Savings Goals"])
    def api_list_goals(user_id: int = 1):
        return goal_service.list_goals(user_id=user_id)

    @app.get("/api/analytics/summary", tags=["Module 5: Analytics & Export"])
    def api_financial_summary(user_id: int = 1, month: Optional[str] = None):
        return analytics_service.get_financial_summary(user_id=user_id, month=month)

    @app.get("/api/analytics/export", tags=["Module 5: Analytics & Export"])
    def api_export_statement(
        format: str = Query(default="csv", description="Export strategy: csv, json, or md"),
        user_id: int = 1,
        month: Optional[str] = None,
    ):
        try:
            result = analytics_service.export_statement(
                user_id=user_id, format_name=format, month=month
            )
            return PlainTextResponse(
                content=result["content"], media_type=result["content_type"]
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


def get_app() -> FastAPI:
    return create_app()


if not os.environ.get("PYTEST_CURRENT_TEST"):
    app = create_app()
