"""FastAPI routes for the ATM project, including expiring customer/admin sessions."""

import hmac
import logging
import os
import secrets
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Header, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from atm.core import ATM, ATMError
from atm.schemas import (
    RegisterRequest, LoginRequest, AmountRequest, TransferRequest,
    ChangePinRequest, CustomerChangePinRequest, AdminLoginRequest, AmountOnlyRequest, TransferToRequest,
    ForgotPinRequest,
)

logging.basicConfig(
    filename="atm.log", level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("atm")

atm = ATM(data_dir=os.getenv("ATM_DATA_DIR", "data"))
atm.seed_demo_data()
app = FastAPI(title="ATM Simulation API", version="2.0.0")
BASE_DIR = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

SESSION_TTL_SECONDS = 30 * 60
_SESSIONS: dict[str, dict] = {}
_SESSION_LOCK = threading.RLock()


@app.get("/ui", include_in_schema=False)
def banking_ui():
    return FileResponse(BASE_DIR / "templates" / "index.html")


@app.get("/admin/ui", include_in_schema=False)
def admin_ui():
    return FileResponse(BASE_DIR / "templates" / "admin.html")


def run_action(function, *args):
    try:
        result = function(*args)
        logger.info("Successful operation: %s", function.__name__)
        return result
    except ATMError as exc:
        logger.warning("ATM operation rejected (%s): %s", function.__name__, exc)
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Unexpected error in %s", function.__name__)
        raise HTTPException(status_code=500, detail="Internal server error.")


def create_session(principal: dict) -> dict:
    token = secrets.token_urlsafe(40)
    expires_at = time.time() + SESSION_TTL_SECONDS
    with _SESSION_LOCK:
        now = time.time()
        for old_token, session in list(_SESSIONS.items()):
            if session.get("expires_at", 0) <= now:
                _SESSIONS.pop(old_token, None)
        _SESSIONS[token] = {**principal, "expires_at": expires_at}
    return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_TTL_SECONDS}


def get_session(authorization: str | None, expected_role: str | None = None) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    token = authorization[7:].strip()
    with _SESSION_LOCK:
        session = _SESSIONS.get(token)
        if not session:
            raise HTTPException(status_code=401, detail="Session is invalid. Please sign in again.")
        if session["expires_at"] <= time.time():
            _SESSIONS.pop(token, None)
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
        if expected_role and session.get("role") != expected_role:
            raise HTTPException(status_code=403, detail="You are not authorized to perform this action.")
        return dict(session)


def customer_account(authorization: str | None) -> str:
    return str(get_session(authorization, "customer")["account_no"])


def admin_session(authorization: str | None) -> dict:
    return get_session(authorization, "admin")


def build_statement_pdf(account: dict, transactions: list[dict]) -> bytes:
    """Build a small, dependency-free PDF statement (A4, Helvetica, WinAnsi text)."""
    lines = [
        "ATM BANK - CUSTOMER ACCOUNT STATEMENT",
        f"Customer: {account['name']}",
        f"Account Number: {account['account_no']}",
        f"Current Balance: INR {account['balance']:.2f}",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "DATE / TIME       TRANSACTION        RELATED ACCOUNT       AMOUNT (INR)  BALANCE",
        "--------------------------------------------------------------------------------",
    ]
    for item in transactions:
        date_text = str(item.get("time", ""))[:16]
        kind = str(item.get("type", ""))[:17]
        related = str(item.get("related_account", ""))[:14] or "-"
        amount = float(item.get("amount", 0))
        balance = float(item.get("balance", 0))
        lines.append(f"{date_text:<17} {kind:<18} {related:<16} {amount:>10.2f} {balance:>10.2f}")
    if not transactions:
        lines.append("No transactions available.")
    lines.extend(["", "This is an electronically generated statement for an educational ATM demo."])

    page_lines = [lines[index:index + 48] for index in range(0, len(lines), 48)] or [[]]
    objects: list[bytes] = []
    # Object numbers: 1 Catalog, 2 Pages, 3 Font, then Page/Contents pairs.
    page_numbers = [4 + index * 2 for index in range(len(page_lines))]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{number} 0 R" for number in page_numbers)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_numbers)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    for page_index, page in enumerate(page_lines):
        page_number = page_numbers[page_index]
        content_number = page_number + 1
        commands = ["BT", "/F1 9 Tf", "48 800 Td", "13 TL"]
        for line in page:
            # Hex strings avoid PDF delimiter/injection issues and retain CP1252 text.
            encoded = str(line).encode("cp1252", errors="replace").hex().upper()
            commands.append(f"<{encoded}> Tj")
            commands.append("T*")
        commands.append("ET")
        stream = "\n".join(commands).encode("ascii")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_number} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF".encode()
    )
    return bytes(pdf)


@app.get("/")
def home():
    return {"message": "ATM API is running. Open /ui for customer banking or /admin/ui for administration."}


@app.post("/register")
def register(data: RegisterRequest):
    return run_action(atm.create_account, data.name, data.email, data.mobile, data.pin, data.opening_deposit)


@app.post("/login")
def login(data: LoginRequest):
    user = run_action(atm.authenticate, data.account_no, data.pin)
    session = create_session({"role": "customer", "account_no": user["account_no"], "name": user["name"]})
    return {**session, **user}


@app.post("/forgot-pin")
def forgot_pin(data: ForgotPinRequest):
    result = run_action(
        atm.reset_pin_with_recovery, data.account_no, data.email, data.mobile, data.new_pin
    )
    # A PIN reset invalidates all customer sessions for this account.
    with _SESSION_LOCK:
        for token, session in list(_SESSIONS.items()):
            if session.get("role") == "customer" and session.get("account_no") == data.account_no:
                _SESSIONS.pop(token, None)
    return result


@app.post("/admin/login")
def admin_login(data: AdminLoginRequest):
    configured_key = os.getenv("ATM_ADMIN_KEY", "")
    if not configured_key:
        raise HTTPException(status_code=503, detail="Administrator login is not configured. Set ATM_ADMIN_KEY first.")
    if not hmac.compare_digest(data.admin_key, configured_key):
        logger.warning("Rejected administrator login attempt")
        raise HTTPException(status_code=401, detail="Invalid administrator key.")
    session = create_session({"role": "admin", "name": "Administrator"})
    logger.info("Administrator session created")
    return {**session, "role": "admin", "name": "Administrator"}


@app.post("/logout")
def logout(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        return {"message": "Signed out."}
    token = authorization[7:].strip()
    with _SESSION_LOCK:
        _SESSIONS.pop(token, None)
    return {"message": "Signed out."}


@app.get("/me")
def me(authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    return run_action(atm.account_details, account_no)


@app.get("/me/balance")
def my_balance(authorization: str | None = Header(default=None)):
    return run_action(atm.balance, customer_account(authorization))


@app.post("/me/deposit")
def my_deposit(data: AmountOnlyRequest, authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    return run_action(atm.deposit, account_no, data.amount)


@app.post("/me/withdraw")
def my_withdraw(data: AmountOnlyRequest, authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    return run_action(atm.withdraw, account_no, data.amount)


@app.post("/me/transfer")
def my_transfer(data: TransferToRequest, authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    return run_action(atm.transfer, account_no, data.to_account, data.amount)


@app.get("/me/statement")
def my_statement(authorization: str | None = Header(default=None)):
    return run_action(atm.full_statement, customer_account(authorization))


@app.get("/me/statement.pdf")
def my_statement_pdf(authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    account = run_action(atm.account_details, account_no)
    transactions = run_action(atm.full_statement, account_no)
    pdf = build_statement_pdf(account, transactions)
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="ATM_Statement_{account_no}.pdf"'},
    )


@app.post("/me/change-pin")
def my_change_pin(data: CustomerChangePinRequest, authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    result = run_action(atm.change_pin, account_no, data.old_pin, data.new_pin)
    current_token = authorization[7:].strip()
    with _SESSION_LOCK:
        for token, session in list(_SESSIONS.items()):
            if session.get("role") == "customer" and session.get("account_no") == account_no and token != current_token:
                _SESSIONS.pop(token, None)
    return result


@app.delete("/me/account")
def my_close_account(authorization: str | None = Header(default=None)):
    account_no = customer_account(authorization)
    result = run_action(atm.close_account, account_no)
    # Revoke this session immediately after account closure.
    token = authorization[7:].strip()
    with _SESSION_LOCK:
        _SESSIONS.pop(token, None)
    return result


# Compatibility endpoints remain available, but the session principal must match
# the requested account. Supplying another customer's account number is rejected.
@app.get("/balance/{account_no}")
def balance(account_no: str, authorization: str | None = Header(default=None)):
    if customer_account(authorization) != account_no:
        raise HTTPException(status_code=403, detail="You cannot access another customer's account.")
    return run_action(atm.balance, account_no)


@app.post("/deposit")
def deposit(data: AmountRequest, authorization: str | None = Header(default=None)):
    if customer_account(authorization) != data.account_no:
        raise HTTPException(status_code=403, detail="You cannot access another customer's account.")
    return run_action(atm.deposit, data.account_no, data.amount)


@app.post("/withdraw")
def withdraw(data: AmountRequest, authorization: str | None = Header(default=None)):
    if customer_account(authorization) != data.account_no:
        raise HTTPException(status_code=403, detail="You cannot access another customer's account.")
    return run_action(atm.withdraw, data.account_no, data.amount)


@app.post("/transfer")
def transfer(data: TransferRequest, authorization: str | None = Header(default=None)):
    if customer_account(authorization) != data.from_account:
        raise HTTPException(status_code=403, detail="You cannot transfer from another customer's account.")
    return run_action(atm.transfer, data.from_account, data.to_account, data.amount)


@app.get("/statement/{account_no}")
def statement(account_no: str, limit: int = Query(default=5, ge=1, le=50), authorization: str | None = Header(default=None)):
    if customer_account(authorization) != account_no:
        raise HTTPException(status_code=403, detail="You cannot access another customer's account.")
    return run_action(atm.mini_statement, account_no, limit)


@app.post("/change-pin")
def change_pin(data: ChangePinRequest, authorization: str | None = Header(default=None)):
    if customer_account(authorization) != data.account_no:
        raise HTTPException(status_code=403, detail="You cannot change another customer's PIN.")
    result = run_action(atm.change_pin, data.account_no, data.old_pin, data.new_pin)
    current_token = authorization[7:].strip()
    with _SESSION_LOCK:
        for token, session in list(_SESSIONS.items()):
            if session.get("role") == "customer" and session.get("account_no") == data.account_no and token != current_token:
                _SESSIONS.pop(token, None)
    return result


# Administrator dashboard and management APIs require a valid admin session.
@app.get("/admin/summary")
def admin_summary(authorization: str | None = Header(default=None)):
    admin_session(authorization)
    return atm.admin_summary()


@app.get("/admin/accounts")
def admin_accounts(q: str = "", include_closed: bool = False, authorization: str | None = Header(default=None)):
    admin_session(authorization)
    return atm.admin_list_accounts(q, include_closed)


@app.get("/admin/accounts/{account_no}/statement")
def admin_account_statement(account_no: str, authorization: str | None = Header(default=None)):
    admin_session(authorization)
    return run_action(atm.admin_account_statement, account_no)


@app.patch("/admin/accounts/{account_no}/block")
def block_account(account_no: str, blocked: bool = True, authorization: str | None = Header(default=None)):
    admin_session(authorization)
    return run_action(atm.admin_set_blocked, account_no, blocked)


@app.delete("/admin/accounts/{account_no}")
def admin_close_account(account_no: str, authorization: str | None = Header(default=None)):
    admin_session(authorization)
    return run_action(atm.close_account, account_no, True)
