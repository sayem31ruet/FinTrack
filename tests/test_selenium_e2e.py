"""
Selenium End-to-End (E2E) Browser UI Tests for FinTrack.
Spins up the live FastAPI web server on an ephemeral port and drives Headless Chrome
to test wallet creation, budget threshold alerts, and transaction balance updates.
"""

import socket
import threading
import time
import pytest
import uvicorn
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

from app.main import create_app


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_server_url(tmp_path_factory):
    """Launch FastAPI application in a background thread for Selenium UI testing."""
    db_file = str(tmp_path_factory.mktemp("e2e") / "selenium_e2e.db")
    app = create_app(db_path=db_file)
    port = _get_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait until server socket accepts connections
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)

    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


@pytest.fixture
def chrome_driver():
    """Initialize headless Chrome WebDriver; skip gracefully if browser binary is unavailable."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    try:
        driver = webdriver.Chrome(options=options)
        driver.implicitly_wait(3)
    except Exception as exc:
        pytest.skip(f"Headless Chrome WebDriver not available in current environment: {exc}")
    yield driver
    driver.quit()


def test_selenium_end_to_end_wallet_transaction_and_budget_alert(live_server_url, chrome_driver):
    """
    E2E User Journey:
    1. Open FinTrack Dashboard
    2. Create a wallet 'bKash Personal' with 10,000 BDT
    3. Set a monthly 'Food' budget of 2,000 BDT
    4. Record an expense of 2,100 BDT under 'Food'
    5. Verify updated balance (7,900.00 BDT) and EXCEEDED alert banner in the DOM
    """
    chrome_driver.get(live_server_url)
    assert "FinTrack" in chrome_driver.title

    # 1. Create Wallet
    chrome_driver.find_element(By.ID, "wallet-name").send_keys("bKash Personal")
    bal_input = chrome_driver.find_element(By.ID, "wallet-balance")
    bal_input.clear()
    bal_input.send_keys("10000")
    chrome_driver.find_element(By.ID, "create-wallet-btn").click()

    assert "10000.00 BDT" in chrome_driver.find_element(By.ID, "total-balance-val").text

    # 2. Set Monthly Budget for Food (2000 BDT)
    chrome_driver.find_element(By.ID, "budget-category").send_keys("Food")
    chrome_driver.find_element(By.ID, "budget-limit").send_keys("2000")
    chrome_driver.find_element(By.ID, "set-budget-btn").click()

    # 3. Record Expense of 2100 BDT under Food (exceeds 2000 BDT budget)
    chrome_driver.find_element(By.ID, "tx-amount").send_keys("2100")
    chrome_driver.find_element(By.ID, "tx-category").send_keys("Food")
    chrome_driver.find_element(By.ID, "tx-description").send_keys("Semester Dinner")
    chrome_driver.find_element(By.ID, "record-tx-btn").click()

    # 4. Assert wallet balance updated to 7900.00 BDT & EXCEEDED banner rendered
    assert "7900.00 BDT" in chrome_driver.find_element(By.ID, "total-balance-val").text
    alerts_text = chrome_driver.find_element(By.ID, "alerts-container").text
    assert "EXCEEDED" in alerts_text
