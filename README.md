# ATM Simulation Project

An educational multi-customer ATM application built with **Python, FastAPI, Pydantic, CSV, HTML, CSS, JavaScript and Pytest**. It demonstrates the five learning modules: APIs, FastAPI, Logging, Pytest and Pydantic.

> This is a learning/demo application, not production banking software. Use synthetic customer information only. Do not expose it to the public internet or use real customer funds or data.

## 1. Features

### Customer website — `/ui`
- Customer registration with email and 10-digit mobile validation, including duplicate checks.
- Four-digit PIN stored as a salted PBKDF2-HMAC-SHA256 hash.
- Customer sign-in with an expiring bearer session.
- Forgot PIN screen that verifies the account number plus registered email and mobile number before resetting the PIN. This demo recovery flow does not send an OTP.
- Balance enquiry, deposits, withdrawals and account-to-account transfers.
- Mini statement and complete transaction history.
- Print-friendly statement and downloadable PDF statement.
- Website-based Change PIN with old-PIN verification, new-PIN confirmation and clear result feedback.
- Customer account closure with confirmation. Closure requires a zero balance; history is retained for audit.
- Logout revokes the current session.

### Administrator website — `/admin/ui`
- Administrator sign-in using an environment-configured key.
- Dashboard statistics: active accounts, blocked accounts, closed accounts and total active balance.
- Search accounts by name, email, mobile number or account number.
- View a customer's complete transaction history.
- Block and unblock accounts.
- Close zero-balance accounts with confirmation. Historical transactions remain available to the administrator.
- Option to include closed accounts in the account list.

### Banking rules
- Account numbers use a project-specific 14-digit format: `42` plus a sequential 12-digit number.
- An account is blocked after three incorrect PIN attempts.
- Withdrawals must be in multiples of ₹100.
- Default daily withdrawal limit is ₹20,000 per account.
- Transfers reject same-account transfers, insufficient balances, and blocked/closed accounts.
- Ten demo accounts are seeded only when the users CSV is empty. Existing customer data is not overwritten.

## 2. Project structure

```text
ATM_Project/
├── atm/
│   ├── __init__.py
│   ├── core.py
│   ├── schemas.py
│   └── api.py
├── static/
│   ├── css/style.css
│   └── js/
│       ├── app.js
│       └── admin.js
├── templates/
│   ├── index.html
│   └── admin.html
├── tests/
│   └── test_atm.py
├── main.py
├── requirements.txt
└── README.md
```

At first startup, the application creates `data/users.csv`, `data/transactions.csv` and `atm.log`. Keep the `data` folder to preserve demo accounts and transactions. Back up both CSV files before manually editing them.

## 3. Installation and startup (Windows)

Open PowerShell in the `ATM_Project` directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:ATM_ADMIN_KEY="use-a-private-local-admin-key"
python main.py
```

There is deliberately **no default administrator password**. Configure `ATM_ADMIN_KEY` before administrator sign-in. The default data location is the `data` folder inside the project. To use another location, set `ATM_DATA_DIR`, for example `$env:ATM_DATA_DIR="$PWD\atm-data"`.

For Linux/macOS, activate with `source .venv/bin/activate`, set the key with `export ATM_ADMIN_KEY="use-a-private-local-admin-key"`, and run `python main.py`.

Open:
- Customer website: `http://127.0.0.1:8000/ui`
- Administrator website: `http://127.0.0.1:8000/admin/ui`
- FastAPI documentation: `http://127.0.0.1:8000/docs`

## 4. Demo customer accounts

The following ten sample customers and sequential account numbers are retained. PINs are disclosed here only for local project demonstration.

| Customer | Account number | Demo PIN |
|---|---:|---:|
| Aarav Sharma | `42000000000001` | `1001` |
| Diya Reddy | `42000000000002` | `1002` |
| Arjun Kumar | `42000000000003` | `1003` |
| Ananya Patel | `42000000000004` | `1004` |
| Ishaan Gupta | `42000000000005` | `1005` |
| Meera Nair | `42000000000006` | `1006` |
| Kabir Singh | `42000000000007` | `1007` |
| Saanvi Rao | `42000000000008` | `1008` |
| Vivaan Das | `42000000000009` | `1009` |
| Ira Menon | `42000000000010` | `1010` |

If the project already has a non-empty `data` folder, demo seeding is skipped. Existing data is not reset. If you want a clean demo installation, back up and rename the data folder first; do not do this if you need to keep its transactions.

## 5. API endpoints

All customer operations below require the customer access token in `Authorization: Bearer <token>`. The access token is returned by customer login.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/register` | Register customer |
| POST | `/login` | Verify PIN and issue customer session |
| POST | `/forgot-pin` | Reset PIN after matching registered account, email and mobile details |
| POST | `/logout` | Revoke current session |
| GET | `/me` | Current customer profile |
| GET | `/me/balance` | Current customer balance |
| POST | `/me/deposit` | Deposit using `{"amount": 500}` |
| POST | `/me/withdraw` | Withdraw using `{"amount": 500}` |
| POST | `/me/transfer` | Transfer using `{"to_account": "42000000000002", "amount": 500}` |
| GET | `/me/statement` | Complete customer transaction history |
| GET | `/me/statement.pdf` | Download complete statement as PDF |
| POST | `/me/change-pin` | Change PIN using `old_pin` and `new_pin` |
| DELETE | `/me/account` | Close zero-balance customer account |
| POST | `/admin/login` | Verify admin key and issue admin session |

All admin operations require the separate administrator access token in `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/admin/summary` | Dashboard statistics |
| GET | `/admin/accounts` | List/search accounts; supports `q` and `include_closed` |
| GET | `/admin/accounts/{account_no}/statement` | View a customer's complete history |
| PATCH | `/admin/accounts/{account_no}/block?blocked=true` | Block or unblock an account |
| DELETE | `/admin/accounts/{account_no}` | Close a zero-balance account |

The older `/balance/{account_no}`, `/deposit`, `/withdraw`, `/transfer`, `/statement/{account_no}` and `/change-pin` routes remain for compatibility. They now require a customer session and reject attempts to operate on another customer's account.

## 6. Automated tests

Run from the project directory:

```powershell
pytest -v
```

The test suite covers registration, duplicate email/mobile rejection, PIN validation/hashing/change/recovery, account numbering, demo seeding, deposits, withdrawals, daily limits, transfers, blocked recipients, full statements, zero-balance account closure, concurrent deposits, session authorization and PDF generation.

## 7. Security and reliability notes

- PINs are stored as PBKDF2-HMAC-SHA256 hashes with a random per-account salt (200,000 iterations), not as plain text.
- Customer and administrator APIs use separate server-side bearer sessions. Sessions expire after 30 minutes and are revoked on logout. Changing a customer's PIN revokes that customer's other active sessions.
- Sessions are held in process memory, so restarting the server invalidates active sessions. This is suitable for a single-process learning demo; a multi-worker deployment needs a shared session store.
- Customer account identity is taken from the authenticated session, not from an account number supplied by the browser.
- Admin login is disabled until `ATM_ADMIN_KEY` is configured. Keep that key private.
- CSV writes use temporary files and atomic file replacement for each CSV. A process-local lock serializes operations inside this process. CSV does not provide multi-process database transaction guarantees; production use requires a transactional database.
- Account closure is a soft closure: it prevents login/transactions while preserving historical statements. A zero balance is required so funds cannot be discarded by closure.
- Forgot-PIN recovery in this educational build checks the account number, registered email and mobile number. It does not send or verify an email/SMS OTP; do not use this recovery design for real banking. A production implementation must use verified, short-lived OTPs, rate limiting and secure audit logging.
- This project does not implement real banking integration, production-grade fraud controls, HTTPS deployment or login rate-limiting for the administrator key.

## 8. Five learning modules

1. **APIs:** REST endpoints for registration, authentication, account operations, statements and administration.
2. **FastAPI:** Application routing, request handling, headers, file responses and generated API documentation.
3. **Logging:** Successful and rejected operations are recorded in `atm.log`.
4. **Pytest:** Automated tests cover core banking rules and API authentication/authorization.
5. **Pydantic:** Request schemas validate account numbers, email addresses, mobile numbers, PINs and amounts.


### Customer contact validation

- Registration and Forgot PIN accept Gmail addresses only (the domain must be exactly `@gmail.com`; matching is case-insensitive).
- Indian mobile numbers may be entered as 10 digits, `+91` plus 10 digits, `91` plus 10 digits, or `0` plus 10 digits. The server stores the normalized 10-digit number, which must start with 6, 7, 8, or 9.
- The browser performs an early check, and the backend validates again.
- The ten built-in sample accounts use synthetic `@gmail.com` placeholder addresses. On startup, the app migrates only those exact legacy sample addresses from `@example.com` to `@gmail.com`; it does not rewrite other customer records. No actual email/SMS OTP is sent by the demo recovery flow.
