"""
Persistent SQLite Storage Layer for FinTrack.
Provides ACID-compliant database operations across all 5 functional modules:
1. Users & Wallets (Accounts)
2. Transactions (Income, Expense, Transfer)
3. Budgets & Threshold Alerts
4. Savings Goals & Allocations
5. Analytics & Reporting queries
"""

import sqlite3
import hashlib
from contextlib import contextmanager
from typing import Dict, List, Optional, Any


def hash_password(password: str) -> str:
    """Hash user password using SHA-256 with static salt for deterministic auth."""
    salted = f"fintrack_salt_{password}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()


class DatabaseRepository:
    """SQLite database repository managing persistent entities for FinTrack."""

    def __init__(self, db_path: str = "fintrack.db"):
        self.db_path = db_path
        self._persistent_conn: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            self._persistent_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._persistent_conn.row_factory = sqlite3.Row
        self.init_db()

    def close(self) -> None:
        if self._persistent_conn is not None:
            self._persistent_conn.close()
            self._persistent_conn = None

    @contextmanager
    def get_connection(self):
        """Yield a database connection with row factory and automatic commit."""
        if self._persistent_conn is not None:
            try:
                yield self._persistent_conn
                self._persistent_conn.commit()
            except Exception:
                self._persistent_conn.rollback()
                raise
        else:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def init_db(self) -> None:
        """Create tables for all 5 functional modules if they do not exist."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS wallets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    wallet_type TEXT NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'BDT',
                    balance REAL NOT NULL DEFAULT 0.0,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wallet_id INTEGER NOT NULL,
                    target_wallet_id INTEGER,
                    tx_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount REAL NOT NULL,
                    original_amount REAL NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'BDT',
                    description TEXT,
                    tx_date TEXT NOT NULL,
                    FOREIGN KEY (wallet_id) REFERENCES wallets(id)
                );

                CREATE TABLE IF NOT EXISTS budgets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    monthly_limit REAL NOT NULL,
                    month TEXT NOT NULL,
                    alert_threshold REAL NOT NULL DEFAULT 0.80,
                    UNIQUE(user_id, category, month),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    month TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS savings_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    target_amount REAL NOT NULL,
                    current_amount REAL NOT NULL DEFAULT 0.0,
                    deadline TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                """
            )

    # ------------------------------------------------------------------
    # Module 1: User & Wallet Management
    # ------------------------------------------------------------------
    def create_user(self, username: str, email: str, password: str) -> Dict[str, Any]:
        if not username or not email or len(password) < 4:
            raise ValueError("Invalid user details or password too short")
        pwd_hash = hash_password(password)
        with self.get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, pwd_hash),
            )
            user_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, username, email, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row)

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        pwd_hash = hash_password(password)
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT id, username, email, created_at FROM users WHERE username = ? AND password_hash = ?",
                (username, pwd_hash),
            ).fetchone()
            return dict(row) if row else None

    def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT id, username, email, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def create_wallet(
        self,
        user_id: int,
        name: str,
        wallet_type: str,
        initial_balance: float = 0.0,
        currency: str = "BDT",
    ) -> Dict[str, Any]:
        if initial_balance < 0:
            raise ValueError("Initial wallet balance cannot be negative")
        with self.get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO wallets (user_id, name, wallet_type, currency, balance) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, wallet_type, currency, round(initial_balance, 2)),
            )
            wallet_id = cur.lastrowid
            row = conn.execute("SELECT * FROM wallets WHERE id = ?", (wallet_id,)).fetchone()
            return dict(row)

    def get_wallet(self, wallet_id: int) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM wallets WHERE id = ?", (wallet_id,)).fetchone()
            return dict(row) if row else None

    def list_wallets(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM wallets WHERE user_id = ? ORDER BY id ASC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM wallets ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def update_wallet_balance(self, wallet_id: int, new_balance: float) -> Dict[str, Any]:
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE wallets SET balance = ? WHERE id = ?",
                (round(new_balance, 2), wallet_id),
            )
            row = conn.execute("SELECT * FROM wallets WHERE id = ?", (wallet_id,)).fetchone()
            return dict(row)

    # ------------------------------------------------------------------
    # Module 2: Transaction Persistence
    # ------------------------------------------------------------------
    def save_transaction(
        self,
        wallet_id: int,
        tx_type: str,
        category: str,
        amount: float,
        original_amount: float,
        currency: str,
        description: str,
        tx_date: str,
        target_wallet_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        with self.get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions
                (wallet_id, target_wallet_id, tx_type, category, amount, original_amount, currency, description, tx_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wallet_id,
                    target_wallet_id,
                    tx_type,
                    category,
                    round(amount, 2),
                    round(original_amount, 2),
                    currency,
                    description,
                    tx_date,
                ),
            )
            tx_id = cur.lastrowid
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            return dict(row)

    def list_transactions(
        self,
        wallet_id: Optional[int] = None,
        category: Optional[str] = None,
        month: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM transactions WHERE 1=1"
        params: List[Any] = []
        if wallet_id is not None:
            query += " AND wallet_id = ?"
            params.append(wallet_id)
        if category is not None:
            query += " AND LOWER(category) = LOWER(?)"
            params.append(category)
        if month is not None:
            query += " AND substr(tx_date, 1, 7) = ?"
            params.append(month)
        query += " ORDER BY id DESC"
        with self.get_connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def delete_transaction(self, tx_id: int) -> bool:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            return True

    # ------------------------------------------------------------------
    # Module 3: Budgets & Alerts
    # ------------------------------------------------------------------
    def set_budget(
        self,
        user_id: int,
        category: str,
        monthly_limit: float,
        month: str,
        alert_threshold: float = 0.80,
    ) -> Dict[str, Any]:
        if monthly_limit <= 0:
            raise ValueError("Budget monthly limit must be positive")
        if not (0 < alert_threshold <= 1.0):
            raise ValueError("Alert threshold must be between 0 and 1.0")
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO budgets (user_id, category, monthly_limit, month, alert_threshold)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, category, month)
                DO UPDATE SET monthly_limit = excluded.monthly_limit,
                              alert_threshold = excluded.alert_threshold
                """,
                (user_id, category, round(monthly_limit, 2), month, alert_threshold),
            )
            row = conn.execute(
                "SELECT * FROM budgets WHERE user_id = ? AND category = ? AND month = ?",
                (user_id, category, month),
            ).fetchone()
            return dict(row)

    def get_budget(self, user_id: int, category: str, month: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM budgets WHERE user_id = ? AND LOWER(category) = LOWER(?) AND month = ?",
                (user_id, category, month),
            ).fetchone()
            return dict(row) if row else None

    def list_budgets(self, user_id: int, month: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            if month:
                rows = conn.execute(
                    "SELECT * FROM budgets WHERE user_id = ? AND month = ? ORDER BY category ASC",
                    (user_id, month),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM budgets WHERE user_id = ? ORDER BY month DESC, category ASC",
                    (user_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_category_spent(self, user_id: int, category: str, month: str) -> float:
        with self.get_connection() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(t.amount), 0.0) as total
                FROM transactions t
                JOIN wallets w ON t.wallet_id = w.id
                WHERE w.user_id = ?
                  AND t.tx_type = 'EXPENSE'
                  AND LOWER(t.category) = LOWER(?)
                  AND substr(t.tx_date, 1, 7) = ?
                """,
                (user_id, category, month),
            ).fetchone()
            return round(float(row["total"]), 2) if row else 0.0

    def create_alert(
        self, user_id: int, category: str, month: str, level: str, message: str
    ) -> Dict[str, Any]:
        with self.get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO alerts (user_id, category, month, level, message) VALUES (?, ?, ?, ?, ?)",
                (user_id, category, month, level, message),
            )
            alert_id = cur.lastrowid
            row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
            return dict(row)

    def list_alerts(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM alerts WHERE user_id = ? ORDER BY id DESC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Module 4: Savings Goals
    # ------------------------------------------------------------------
    def create_savings_goal(
        self,
        user_id: int,
        title: str,
        target_amount: float,
        deadline: str,
        current_amount: float = 0.0,
    ) -> Dict[str, Any]:
        if target_amount <= 0:
            raise ValueError("Target amount must be greater than zero")
        if current_amount < 0:
            raise ValueError("Initial current amount cannot be negative")
        status = "COMPLETED" if current_amount >= target_amount else "ACTIVE"
        with self.get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO savings_goals (user_id, title, target_amount, current_amount, deadline, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, title, round(target_amount, 2), round(current_amount, 2), deadline, status),
            )
            goal_id = cur.lastrowid
            row = conn.execute("SELECT * FROM savings_goals WHERE id = ?", (goal_id,)).fetchone()
            return dict(row)

    def get_savings_goal(self, goal_id: int) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM savings_goals WHERE id = ?", (goal_id,)).fetchone()
            return dict(row) if row else None

    def update_savings_goal_amount(self, goal_id: int, new_amount: float) -> Dict[str, Any]:
        goal = self.get_savings_goal(goal_id)
        if not goal:
            raise ValueError(f"Savings goal {goal_id} not found")
        status = "COMPLETED" if new_amount >= goal["target_amount"] else "ACTIVE"
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE savings_goals SET current_amount = ?, status = ? WHERE id = ?",
                (round(new_amount, 2), status, goal_id),
            )
            row = conn.execute("SELECT * FROM savings_goals WHERE id = ?", (goal_id,)).fetchone()
            return dict(row)

    def list_savings_goals(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM savings_goals WHERE user_id = ? ORDER BY id ASC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM savings_goals ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]
