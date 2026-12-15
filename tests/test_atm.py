import pytest
from atm.core import ATM, ATMError
from atm.schemas import RegisterRequest, ForgotPinRequest
from atm.validation import normalize_gmail_address, normalize_indian_mobile


@pytest.fixture
def atm(tmp_path):
    return ATM(data_dir=tmp_path, daily_limit=1000)


@pytest.fixture
def two_accounts(atm):
    first = atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 5000)
    second = atm.create_account("Rahul", "rahul@gmail.com", "9876543211", "5678", 1000)
    return first, second


def test_gmail_only_email_validation_and_normalization():
    assert normalize_gmail_address("  User.Name+atm@gmail.com ") == "user.name+atm@gmail.com"
    with pytest.raises(ValueError, match="gmail.com"):
        normalize_gmail_address("user@yahoo.com")
    with pytest.raises(ValueError, match="gmail.com"):
        normalize_gmail_address("user@gmail.com.example.org")


def test_indian_mobile_validation_and_normalization():
    assert normalize_indian_mobile("9876543210") == "9876543210"
    assert normalize_indian_mobile("+91 98765-43210") == "9876543210"
    assert normalize_indian_mobile("919876543210") == "9876543210"
    assert normalize_indian_mobile("09876543210") == "9876543210"
    with pytest.raises(ValueError, match="Indian mobile"):
        normalize_indian_mobile("5123456789")


def test_register_and_forgot_pin_schemas_apply_contact_validation():
    registration = RegisterRequest(
        name="Test Customer", email="TEST.USER@gmail.com", mobile="+91 98765 43210",
        pin="1234", opening_deposit=100,
    )
    assert registration.email == "test.user@gmail.com"
    assert registration.mobile == "9876543210"

    recovery = ForgotPinRequest(
        account_no="42000000000001", email="test.user@gmail.com",
        mobile="09876543210", new_pin="4321",
    )
    assert recovery.mobile == "9876543210"

    with pytest.raises(ValueError):
        RegisterRequest(
            name="Test Customer", email="test@yahoo.com", mobile="9876543210",
            pin="1234", opening_deposit=100,
        )
    with pytest.raises(ValueError):
        ForgotPinRequest(
            account_no="42000000000001", email="test.user@gmail.com",
            mobile="5123456789", new_pin="4321",
        )


def test_account_creation_and_login(atm):
    account = atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 500)
    result = atm.authenticate(account["account_no"], "1234")
    assert result["name"] == "Aryan"




def test_core_rejects_non_gmail_and_invalid_indian_mobile(atm):
    with pytest.raises(ATMError, match="gmail.com"):
        atm.create_account("Aryan", "aryan@yahoo.com", "9876543210", "1234", 500)
    with pytest.raises(ATMError, match="Indian mobile"):
        atm.create_account("Aryan", "aryan@gmail.com", "5123456789", "1234", 500)


def test_core_stores_normalized_indian_mobile(atm):
    account = atm.create_account("Aryan", "ARYAN@GMAIL.COM", "+91 98765-43210", "1234", 500)
    assert atm._read_users()[account["account_no"]]["email"] == "aryan@gmail.com"
    assert atm._read_users()[account["account_no"]]["mobile"] == "9876543210"

def test_duplicate_email_is_rejected(atm):
    atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 500)
    with pytest.raises(ATMError, match="email"):
        atm.create_account("Other", "aryan@gmail.com", "9876543211", "2222", 500)


def test_pin_is_not_stored_as_plain_text(atm):
    account = atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 500)
    users = atm._read_users()
    saved = users[account["account_no"]]
    assert saved["pin_hash"] != "1234"
    assert "pin" not in saved


def test_deposit(atm, two_accounts):
    first, _ = two_accounts
    result = atm.deposit(first["account_no"], 500)
    assert result["balance"] == 5500


def test_withdraw(atm, two_accounts):
    first, _ = two_accounts
    result = atm.withdraw(first["account_no"], 500)
    assert result["balance"] == 4500


def test_withdrawal_limit(atm, two_accounts):
    first, _ = two_accounts
    atm.withdraw(first["account_no"], 1000)
    with pytest.raises(ATMError, match="Daily withdrawal limit"):
        atm.withdraw(first["account_no"], 100)


def test_transfer(atm, two_accounts):
    first, second = two_accounts
    result = atm.transfer(first["account_no"], second["account_no"], 700)
    assert result["sender_balance"] == 4300
    assert result["receiver_balance"] == 1700


def test_wrong_pin_blocks_account_after_three_attempts(atm):
    account = atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 500)
    for _ in range(3):
        with pytest.raises(ATMError):
            atm.authenticate(account["account_no"], "9999")
    with pytest.raises(ATMError, match="blocked"):
        atm.authenticate(account["account_no"], "1234")


def test_account_numbers_use_sequential_14_digit_format(atm):
    first = atm.create_account("First User", "first@gmail.com", "9876543210", "1234", 500)
    second = atm.create_account("Second User", "second@gmail.com", "9876543211", "1234", 500)
    assert first["account_no"] == "42000000000001"
    assert second["account_no"] == "42000000000002"


def test_demo_seed_creates_ten_accounts_and_histories(tmp_path):
    demo_atm = ATM(data_dir=tmp_path)
    assert demo_atm.seed_demo_data() is True
    assert demo_atm.seed_demo_data() is False
    users = demo_atm.admin_list_accounts()
    assert len(users) == 10
    for user in users:
        statement = demo_atm.mini_statement(user["account_no"], 20)
        assert len(statement) >= 4
        assert len(user["account_no"]) == 14
    assert demo_atm.authenticate("42000000000001", "1001")["name"] == "Aarav Sharma"




def test_existing_demo_seed_emails_migrate_to_gmail_without_changing_accounts(tmp_path):
    demo_atm = ATM(data_dir=tmp_path)
    assert demo_atm.seed_demo_data() is True
    users = demo_atm._read_users()
    users["42000000000001"]["email"] = "aarav.demo@example.com"
    demo_atm._write_users(users)

    # Calling the seed hook during app startup migrates only the known demo row.
    assert demo_atm.seed_demo_data() is False
    migrated = demo_atm._read_users()["42000000000001"]
    assert migrated["email"] == "aarav.demo@gmail.com"
    assert demo_atm.authenticate("42000000000001", "1001")["name"] == "Aarav Sharma"
    assert len(demo_atm.admin_list_accounts()) == 10

def test_duplicate_mobile_is_rejected(atm):
    atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "1234", 500)
    with pytest.raises(ATMError, match="mobile"):
        atm.create_account("Other", "other@gmail.com", "9876543210", "2222", 500)


def test_invalid_email_and_pin_are_rejected(atm):
    with pytest.raises(ATMError, match="email"):
        atm.create_account("Aryan", "not-an-email", "9876543210", "1234", 500)
    with pytest.raises(ATMError, match="PIN"):
        atm.create_account("Aryan", "aryan@gmail.com", "9876543210", "12A4", 500)


def test_change_pin_requires_old_pin_and_updates_hash(atm, two_accounts):
    first, _ = two_accounts
    atm.change_pin(first["account_no"], "1234", "4321")
    assert atm.authenticate(first["account_no"], "4321")["name"] == "Aryan"
    with pytest.raises(ATMError, match="Incorrect PIN"):
        atm.authenticate(first["account_no"], "1234")


def test_complete_statement_returns_more_than_fifty_transactions(atm, two_accounts):
    first, _ = two_accounts
    for _ in range(60):
        atm.deposit(first["account_no"], 1)
    statement = atm.full_statement(first["account_no"])
    assert len(statement) == 61
    assert statement[0]["type"] == "Deposit"


def test_transfer_to_blocked_account_is_rejected(atm, two_accounts):
    first, second = two_accounts
    atm.admin_set_blocked(second["account_no"], True)
    with pytest.raises(ATMError, match="blocked"):
        atm.transfer(first["account_no"], second["account_no"], 100)
    assert atm.balance(first["account_no"])["balance"] == 5000


def test_close_account_requires_zero_balance_and_retains_history(atm, two_accounts):
    first, _ = two_accounts
    with pytest.raises(ATMError, match="remaining balance"):
        atm.close_account(first["account_no"])
    atm.daily_limit = 5000
    atm.withdraw(first["account_no"], 5000)
    result = atm.close_account(first["account_no"])
    assert "closed" in result["message"].lower()
    assert len(atm.admin_account_statement(first["account_no"])) == 3
    assert all(item["account_no"] != first["account_no"] for item in atm.admin_list_accounts())
    assert len(atm.admin_list_accounts(include_closed=True)) == 2
    with pytest.raises(ATMError, match="closed"):
        atm.authenticate(first["account_no"], "1234")


def test_concurrent_deposits_are_serialized(atm, two_accounts):
    from concurrent.futures import ThreadPoolExecutor

    first, _ = two_accounts
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: atm.deposit(first["account_no"], 10), range(40)))
    assert atm.balance(first["account_no"])["balance"] == 5400
    assert len(atm.full_statement(first["account_no"])) == 41




def test_register_api_rejects_non_gmail_and_normalizes_indian_mobile(tmp_path):
    from fastapi.testclient import TestClient
    import atm.api as api_module

    api_module.atm = ATM(data_dir=tmp_path / "gmail-mobile-api-data")
    client = TestClient(api_module.app)

    invalid = client.post("/register", json={
        "name": "API Customer", "email": "customer@yahoo.com",
        "mobile": "9876543210", "pin": "1234", "opening_deposit": 100,
    })
    assert invalid.status_code == 422

    created = client.post("/register", json={
        "name": "API Customer", "email": "CUSTOMER@GMAIL.COM",
        "mobile": "+91 98765-43210", "pin": "1234", "opening_deposit": 100,
    })
    assert created.status_code == 200
    saved = api_module.atm._read_users()[created.json()["account_no"]]
    assert saved["email"] == "customer@gmail.com"
    assert saved["mobile"] == "9876543210"


def test_api_sessions_prevent_cross_account_access_and_pdf_download(tmp_path, monkeypatch):
    monkeypatch.setenv("ATM_DATA_DIR", str(tmp_path / "api-data"))
    monkeypatch.setenv("ATM_ADMIN_KEY", "test-admin-key")
    from fastapi.testclient import TestClient
    import atm.api as api_module

    # Use an isolated API-module store even if this module was imported earlier.
    api_module.atm = ATM(data_dir=tmp_path / "api-data-isolated")
    client = TestClient(api_module.app)
    first = api_module.atm.create_account("A User", "a@gmail.com", "9111111111", "1234", 1000)
    second = api_module.atm.create_account("B User", "b@gmail.com", "9222222222", "5678", 1000)

    assert client.get("/me/balance").status_code == 401
    login = client.post("/login", json={"account_no": first["account_no"], "pin": "1234"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    second_login = client.post("/login", json={"account_no": first["account_no"], "pin": "1234"})
    second_headers = {"Authorization": f"Bearer {second_login.json()['access_token']}"}
    assert client.get("/me/balance", headers=headers).json()["balance"] == 1000
    assert client.get(f"/balance/{second['account_no']}", headers=headers).status_code == 403
    assert client.get("/admin/summary", headers=headers).status_code == 403
    assert len(client.get("/me/statement", headers=headers).json()) == 1
    pin_change = client.post("/me/change-pin", json={"old_pin": "1234", "new_pin": "4321"}, headers=headers)
    assert pin_change.status_code == 200
    assert client.get("/me/balance", headers=second_headers).status_code == 401
    assert api_module.atm.authenticate(first["account_no"], "4321")["name"] == "A User"

    statement_pdf = client.get("/me/statement.pdf", headers=headers)
    assert statement_pdf.status_code == 200
    assert statement_pdf.headers["content-type"].startswith("application/pdf")
    assert statement_pdf.content.startswith(b"%PDF-1.4")

    assert client.get("/admin/summary").status_code == 401
    admin_login = client.post("/admin/login", json={"admin_key": "test-admin-key"})
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    accounts = client.get("/admin/accounts", headers=admin_headers)
    assert accounts.status_code == 200
    assert len(accounts.json()) == 2
    admin_statement = client.get(f"/admin/accounts/{first['account_no']}/statement", headers=admin_headers)
    assert admin_statement.status_code == 200
    assert len(admin_statement.json()) == 1
    blocked = client.patch(f"/admin/accounts/{first['account_no']}/block?blocked=true", headers=admin_headers)
    assert blocked.status_code == 200
    unblocked = client.patch(f"/admin/accounts/{first['account_no']}/block?blocked=false", headers=admin_headers)
    assert unblocked.status_code == 200
    api_module.atm.withdraw(second["account_no"], 1000)
    closed = client.delete(f"/admin/accounts/{second['account_no']}", headers=admin_headers)
    assert closed.status_code == 200
    assert len(client.get("/admin/accounts", headers=admin_headers).json()) == 1
    assert len(client.get("/admin/accounts?include_closed=true", headers=admin_headers).json()) == 2
    signed_out = client.post("/logout", headers=headers)
    assert signed_out.status_code == 200
    assert client.get("/me/balance", headers=headers).status_code == 401


def test_legacy_plain_text_csv_is_migrated_without_losing_account(tmp_path):
    import csv

    users_file = tmp_path / "users.csv"
    transactions_file = tmp_path / "transactions.csv"
    with users_file.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["account_no", "name", "pin", "balance", "blocked"])
        writer.writerow(["42000000000077", "Legacy User", "7788", "250.00", "False"])
    with transactions_file.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["account_no", "time", "type", "amount", "balance"])
        writer.writerow(["42000000000077", "2026-12-01 10:00:00", "Opening Deposit", "250.00", "250.00"])

    legacy_atm = ATM(data_dir=tmp_path)
    assert legacy_atm.authenticate("42000000000077", "7788")["name"] == "Legacy User"
    migrated = legacy_atm._read_users()["42000000000077"]
    assert migrated["pin_hash"] != "7788"
    assert "pin" not in migrated
    assert migrated["closed"] == "False"
    assert legacy_atm.full_statement("42000000000077")[0]["related_account"] == ""


def test_forgot_pin_api_verifies_registered_details_and_revokes_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("ATM_ADMIN_KEY", "test-admin-key")
    from fastapi.testclient import TestClient
    import atm.api as api_module

    api_module.atm = ATM(data_dir=tmp_path / "forgot-pin-data")
    client = TestClient(api_module.app)
    account = api_module.atm.create_account(
        "Recovery User", "recovery@gmail.com", "9876543210", "1234", 500
    )
    original_login = client.post(
        "/login", json={"account_no": account["account_no"], "pin": "1234"}
    )
    assert original_login.status_code == 200
    original_headers = {
        "Authorization": f"Bearer {original_login.json()['access_token']}"
    }
    assert client.get("/me", headers=original_headers).status_code == 200

    invalid_recovery = client.post("/forgot-pin", json={
        "account_no": account["account_no"],
        "email": "wrong@gmail.com",
        "mobile": "9876543210",
        "new_pin": "4321",
    })
    assert invalid_recovery.status_code == 400
    assert api_module.atm.authenticate(account["account_no"], "1234")["name"] == "Recovery User"

    non_gmail_recovery = client.post("/forgot-pin", json={
        "account_no": account["account_no"],
        "email": "recovery@yahoo.com",
        "mobile": "9876543210",
        "new_pin": "4321",
    })
    assert non_gmail_recovery.status_code == 422

    recovered = client.post("/forgot-pin", json={
        "account_no": account["account_no"],
        "email": " RECOVERY@gmail.com ",
        "mobile": "9876543210",
        "new_pin": "4321",
    })
    assert recovered.status_code == 200
    assert "reset successfully" in recovered.json()["message"].lower()
    assert client.get("/me", headers=original_headers).status_code == 401
    assert client.post("/login", json={
        "account_no": account["account_no"], "pin": "1234"
    }).status_code == 400
    new_login = client.post("/login", json={
        "account_no": account["account_no"], "pin": "4321"
    })
    assert new_login.status_code == 200


def test_customer_website_exposes_forgot_pin_and_change_pin_controls(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import atm.api as api_module

    api_module.atm = ATM(data_dir=tmp_path / "website-data")
    client = TestClient(api_module.app)
    page = client.get("/ui")
    assert page.status_code == 200
    assert 'id="showForgotPin"' in page.text
    assert 'id="forgotPinForm"' in page.text
    assert 'id="changePinToggle"' in page.text
    assert 'id="changePinForm"' in page.text
    assert 'pattern="[A-Za-z0-9][A-Za-z0-9._+-]*@gmail\\.com"' in page.text
    script = client.get("/static/js/app.js?v=20261210-3")
    assert script.status_code == 200
    assert "addEventListener('submit'" in script.text
    assert "normalizeGmailAddress" in script.text
    assert "normalizeIndianMobile" in script.text
    assert "/me/change-pin" in script.text
    assert "'/forgot-pin'" in script.text
