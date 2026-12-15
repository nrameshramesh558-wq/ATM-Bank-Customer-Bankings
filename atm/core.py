"""Core ATM business logic. CSV-backed educational simulation with PBKDF2 PIN hashing."""

import csv
import hashlib
import hmac
import os
import secrets
import threading
from datetime import datetime, date
from pathlib import Path

from atm.validation import normalize_gmail_address, normalize_indian_mobile

MAX_LOGIN_ATTEMPTS = 3
DAILY_WITHDRAWAL_LIMIT = 20_000.00


class ATMError(Exception):
    """Expected ATM/business-rule error."""


class ATM:
    def __init__(self, data_dir="data", daily_limit=DAILY_WITHDRAWAL_LIMIT):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_file = self.data_dir / "users.csv"
        self.transactions_file = self.data_dir / "transactions.csv"
        self.daily_limit = float(daily_limit)
        # Protects all reads/writes performed by this application process.
        self._lock = threading.RLock()
        self._ensure_files()

    def _ensure_files(self):
        if not self.users_file.exists():
            with self.users_file.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    "account_no", "name", "email", "mobile", "pin_salt",
                    "pin_hash", "balance", "blocked", "failed_attempts", "closed"
                ])
        if not self.transactions_file.exists():
            with self.transactions_file.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    "account_no", "time", "type", "amount", "balance", "related_account"
                ])

    @staticmethod
    def _hash_pin(pin, salt=None):
        salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", pin.encode("utf-8"), bytes.fromhex(salt), 200_000
        ).hex()
        return salt, digest

    @staticmethod
    def _valid_pin(pin):
        return isinstance(pin, str) and pin.isdigit() and len(pin) == 4

    @staticmethod
    def _is_true(value):
        return str(value).strip().lower() in {"true", "1", "yes"}

    def _read_users(self):
        users = {}
        migrated = False
        with self.users_file.open("r", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                # Migrate the original project CSV, which stored plain-text PINs.
                if not row.get("pin_hash"):
                    old_pin = row.get("pin", "")
                    if not self._valid_pin(old_pin):
                        raise ATMError(
                            "An old account has an invalid PIN. Please review the backup CSV."
                        )
                    salt, digest = self._hash_pin(old_pin)
                    row["pin_salt"], row["pin_hash"] = salt, digest
                    migrated = True
                defaults = {
                    "email": "", "mobile": "", "failed_attempts": "0",
                    "blocked": "False", "closed": "False", "balance": "0",
                    "name": "ATM User", "pin_salt": secrets.token_hex(16),
                }
                for key, value in defaults.items():
                    if not row.get(key):
                        row[key] = value
                        migrated = True
                users[row["account_no"]] = row
        if migrated:
            self._write_users(users)
        return users

    def _write_users(self, users):
        temp = self.users_file.with_suffix(".tmp")
        fields = [
            "account_no", "name", "email", "mobile", "pin_salt", "pin_hash",
            "balance", "blocked", "failed_attempts", "closed"
        ]
        with temp.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for user in users.values():
                writer.writerow({key: user.get(key, "") for key in fields})
        os.replace(temp, self.users_file)

    def _read_transactions(self):
        rows = []
        with self.transactions_file.open("r", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row.setdefault("related_account", "")
                rows.append(row)
        return rows

    def _write_transactions(self, transactions):
        temp = self.transactions_file.with_suffix(".tmp")
        fields = ["account_no", "time", "type", "amount", "balance", "related_account"]
        with temp.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows({key: row.get(key, "") for key in fields} for row in transactions)
        os.replace(temp, self.transactions_file)

    @staticmethod
    def _new_account_number(users):
        # Project-specific format: 2-digit prefix + 12-digit sequence.
        prefix = "42"
        sequence = 0
        for existing in users:
            if existing.startswith(prefix) and len(existing) == 14 and existing.isdigit():
                sequence = max(sequence, int(existing[2:]))
        return f"{prefix}{sequence + 1:012d}"

    def seed_demo_data(self):
        """Create ten sample customers and transaction histories once on an empty database."""
        with self._lock:
            existing_users = self._read_users()
            if existing_users:
                # The previous demo release used example.com placeholders. Update
                # only the exact ten known sample rows so Forgot PIN still works
                # after switching the project to Gmail-only email validation.
                demo_email_migrations = {
                    "42000000000001": ("Aarav Sharma", "aarav.demo@example.com", "aarav.demo@gmail.com"),
                    "42000000000002": ("Diya Reddy", "diya.demo@example.com", "diya.demo@gmail.com"),
                    "42000000000003": ("Arjun Kumar", "arjun.demo@example.com", "arjun.demo@gmail.com"),
                    "42000000000004": ("Ananya Patel", "ananya.demo@example.com", "ananya.demo@gmail.com"),
                    "42000000000005": ("Ishaan Gupta", "ishaan.demo@example.com", "ishaan.demo@gmail.com"),
                    "42000000000006": ("Meera Nair", "meera.demo@example.com", "meera.demo@gmail.com"),
                    "42000000000007": ("Kabir Singh", "kabir.demo@example.com", "kabir.demo@gmail.com"),
                    "42000000000008": ("Saanvi Rao", "saanvi.demo@example.com", "saanvi.demo@gmail.com"),
                    "42000000000009": ("Vivaan Das", "vivaan.demo@example.com", "vivaan.demo@gmail.com"),
                    "42000000000010": ("Ira Menon", "ira.demo@example.com", "ira.demo@gmail.com"),
                }
                migrated_demo_email = False
                for account_no, (demo_name, old_email, new_email) in demo_email_migrations.items():
                    user = existing_users.get(account_no)
                    if (user and user.get("name") == demo_name
                            and user.get("email", "").strip().lower() == old_email):
                        user["email"] = new_email
                        migrated_demo_email = True
                if migrated_demo_email:
                    self._write_users(existing_users)
                return False
            customers = [
                ("Aarav Sharma", "aarav.demo@gmail.com", "9000000001", "1001", 25000),
                ("Diya Reddy", "diya.demo@gmail.com", "9000000002", "1002", 32000),
                ("Arjun Kumar", "arjun.demo@gmail.com", "9000000003", "1003", 18000),
                ("Ananya Patel", "ananya.demo@gmail.com", "9000000004", "1004", 45000),
                ("Ishaan Gupta", "ishaan.demo@gmail.com", "9000000005", "1005", 27500),
                ("Meera Nair", "meera.demo@gmail.com", "9000000006", "1006", 52000),
                ("Kabir Singh", "kabir.demo@gmail.com", "9000000007", "1007", 15000),
                ("Saanvi Rao", "saanvi.demo@gmail.com", "9000000008", "1008", 39000),
                ("Vivaan Das", "vivaan.demo@gmail.com", "9000000009", "1009", 22000),
                ("Ira Menon", "ira.demo@gmail.com", "9000000010", "1010", 61000),
            ]
            accounts = [self.create_account(*customer) for customer in customers]
            for index, account in enumerate(accounts):
                account_no = account["account_no"]
                self.deposit(account_no, (index + 1) * 125)
                self.withdraw(account_no, 100)
                self.deposit(account_no, (index + 2) * 75)
            self.transfer(accounts[0]["account_no"], accounts[1]["account_no"], 500)
            self.transfer(accounts[3]["account_no"], accounts[4]["account_no"], 700)
            self.transfer(accounts[7]["account_no"], accounts[9]["account_no"], 300)
            return True

    @staticmethod
    def _validate_amount(amount):
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise ATMError("Amount must be a valid number.")
        if not (amount > 0 and amount < float("inf")):
            raise ATMError("Amount must be a valid number greater than zero.")
        return round(amount, 2)

    def _add_transaction(self, transactions, account_no, kind, amount, balance, related=""):
        transactions.append({
            "account_no": str(account_no),
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": kind,
            "amount": f"{amount:.2f}",
            "balance": f"{balance:.2f}",
            "related_account": related,
        })

    def create_account(self, name, email, mobile, pin, opening_deposit):
        with self._lock:
            name = str(name).strip()
            if not name:
                raise ATMError("Name cannot be empty.")
            try:
                email = normalize_gmail_address(email)
            except ValueError as exc:
                raise ATMError(str(exc)) from exc
            try:
                mobile = normalize_indian_mobile(mobile)
            except ValueError as exc:
                raise ATMError(str(exc)) from exc
            if not self._valid_pin(pin):
                raise ATMError("PIN must be exactly 4 digits.")
            opening_deposit = self._validate_amount(opening_deposit)
            users = self._read_users()
            for user in users.values():
                if user.get("email", "").lower() == email and not self._is_true(user.get("closed")):
                    raise ATMError("An account already exists with this email.")
                if user.get("mobile", "") == mobile and not self._is_true(user.get("closed")):
                    raise ATMError("An account already exists with this mobile number.")
            salt, pin_hash = self._hash_pin(pin)
            account_no = self._new_account_number(users)
            users[account_no] = {
                "account_no": account_no, "name": name, "email": email,
                "mobile": mobile, "pin_salt": salt, "pin_hash": pin_hash,
                "balance": f"{opening_deposit:.2f}", "blocked": "False",
                "failed_attempts": "0", "closed": "False",
            }
            transactions = self._read_transactions()
            self._add_transaction(transactions, account_no, "Opening Deposit", opening_deposit, opening_deposit)
            self._write_users(users)
            self._write_transactions(transactions)
            return {"account_no": account_no, "name": name, "balance": opening_deposit}

    def authenticate(self, account_no, pin):
        with self._lock:
            users = self._read_users()
            user = users.get(str(account_no))
            if not user:
                raise ATMError("Account not found.")
            if self._is_true(user.get("closed")):
                raise ATMError("This account is closed.")
            if self._is_true(user.get("blocked")):
                raise ATMError("This account is blocked. Contact the administrator.")
            _, supplied_hash = self._hash_pin(pin, user["pin_salt"])
            if hmac.compare_digest(supplied_hash, user["pin_hash"]):
                user["failed_attempts"] = "0"
                self._write_users(users)
                return {"account_no": user["account_no"], "name": user["name"]}
            attempts = int(user.get("failed_attempts", "0")) + 1
            user["failed_attempts"] = str(attempts)
            if attempts >= MAX_LOGIN_ATTEMPTS:
                user["blocked"] = "True"
                self._write_users(users)
                raise ATMError("Too many incorrect PIN attempts. Account blocked.")
            self._write_users(users)
            raise ATMError(f"Incorrect PIN. Attempts remaining: {MAX_LOGIN_ATTEMPTS - attempts}")

    def _get_active_user(self, users, account_no):
        user = users.get(str(account_no))
        if not user:
            raise ATMError("Account not found.")
        if self._is_true(user.get("closed")):
            raise ATMError("This account is closed.")
        if self._is_true(user.get("blocked")):
            raise ATMError("This account is blocked.")
        return user

    def account_details(self, account_no):
        with self._lock:
            users = self._read_users()
            user = users.get(str(account_no))
            if not user or self._is_true(user.get("closed")):
                raise ATMError("Account not found.")
            return {
                "account_no": user["account_no"], "name": user["name"],
                "email": user.get("email", ""), "mobile": user.get("mobile", ""),
                "balance": float(user["balance"]),
            }

    def balance(self, account_no):
        with self._lock:
            users = self._read_users()
            user = self._get_active_user(users, account_no)
            return {"account_no": str(account_no), "balance": float(user["balance"])}

    def deposit(self, account_no, amount):
        with self._lock:
            amount = self._validate_amount(amount)
            users = self._read_users()
            user = self._get_active_user(users, account_no)
            user["balance"] = f"{float(user['balance']) + amount:.2f}"
            transactions = self._read_transactions()
            self._add_transaction(transactions, account_no, "Deposit", amount, float(user["balance"]))
            self._write_users(users)
            self._write_transactions(transactions)
            return {"message": "Deposit successful.", "balance": float(user["balance"])}

    def withdraw(self, account_no, amount):
        with self._lock:
            amount = self._validate_amount(amount)
            if amount % 100 != 0:
                raise ATMError("Withdrawal amount must be in multiples of Rs. 100.")
            users = self._read_users()
            user = self._get_active_user(users, account_no)
            transactions = self._read_transactions()
            today = date.today().isoformat()
            withdrawn_today = sum(
                float(t["amount"]) for t in transactions
                if t["account_no"] == str(account_no) and t["type"] == "Withdraw"
                and t["time"].startswith(today)
            )
            if withdrawn_today + amount > self.daily_limit:
                remaining = max(0, self.daily_limit - withdrawn_today)
                raise ATMError(f"Daily withdrawal limit exceeded. Remaining today: Rs. {remaining:.2f}")
            current = float(user["balance"])
            if amount > current:
                raise ATMError("Insufficient balance.")
            user["balance"] = f"{current - amount:.2f}"
            self._add_transaction(transactions, account_no, "Withdraw", amount, float(user["balance"]))
            self._write_users(users)
            self._write_transactions(transactions)
            return {"message": "Withdrawal successful.", "balance": float(user["balance"])}

    def transfer(self, from_account, to_account, amount):
        with self._lock:
            amount = self._validate_amount(amount)
            if str(from_account) == str(to_account):
                raise ATMError("You cannot transfer money to the same account.")
            users = self._read_users()
            sender = self._get_active_user(users, from_account)
            receiver = self._get_active_user(users, to_account)
            sender_balance = float(sender["balance"])
            if amount > sender_balance:
                raise ATMError("Insufficient balance.")
            sender["balance"] = f"{sender_balance - amount:.2f}"
            receiver["balance"] = f"{float(receiver['balance']) + amount:.2f}"
            transactions = self._read_transactions()
            self._add_transaction(transactions, from_account, "Transfer Sent", amount, float(sender["balance"]), str(to_account))
            self._add_transaction(transactions, to_account, "Transfer Received", amount, float(receiver["balance"]), str(from_account))
            self._write_users(users)
            self._write_transactions(transactions)
            return {
                "message": "Transfer successful.",
                "sender_balance": float(sender["balance"]),
                "receiver_balance": float(receiver["balance"]),
            }

    def mini_statement(self, account_no, limit=5):
        with self._lock:
            users = self._read_users()
            self._get_active_user(users, account_no)
            transactions = [t for t in self._read_transactions() if t["account_no"] == str(account_no)]
            return list(reversed(transactions[-limit:]))

    def full_statement(self, account_no, allow_closed=False):
        with self._lock:
            users = self._read_users()
            user = users.get(str(account_no))
            if not user or (self._is_true(user.get("closed")) and not allow_closed):
                raise ATMError("Account not found.")
            transactions = [t for t in self._read_transactions() if t["account_no"] == str(account_no)]
            return list(reversed(transactions))

    def change_pin(self, account_no, old_pin, new_pin):
        with self._lock:
            if not self._valid_pin(new_pin):
                raise ATMError("New PIN must be exactly 4 digits.")
            self.authenticate(account_no, old_pin)
            users = self._read_users()
            user = self._get_active_user(users, account_no)
            salt, digest = self._hash_pin(new_pin)
            user["pin_salt"], user["pin_hash"] = salt, digest
            self._write_users(users)
            return {"message": "PIN changed successfully."}

    def reset_pin_with_recovery(self, account_no, email, mobile, new_pin):
        """Reset a forgotten PIN after matching the registered account details.

        This is a demo recovery check, not a substitute for a verified OTP flow.
        """
        with self._lock:
            if not self._valid_pin(new_pin):
                raise ATMError("New PIN must be exactly 4 digits.")
            users = self._read_users()
            user = users.get(str(account_no))
            if not user or self._is_true(user.get("closed")):
                raise ATMError("Recovery details do not match an active account.")

            registered_email = str(user.get("email", "")).strip().lower()
            registered_mobile = str(user.get("mobile", "")).strip()
            try:
                supplied_email = normalize_gmail_address(email)
                supplied_mobile = normalize_indian_mobile(mobile)
            except ValueError as exc:
                raise ATMError(str(exc)) from exc
            email_matches = hmac.compare_digest(registered_email, supplied_email)
            mobile_matches = hmac.compare_digest(registered_mobile, supplied_mobile)
            if not (email_matches and mobile_matches):
                raise ATMError("Recovery details do not match an active account.")

            salt, digest = self._hash_pin(new_pin)
            user["pin_salt"], user["pin_hash"] = salt, digest
            user["failed_attempts"] = "0"
            user["blocked"] = "False"
            self._write_users(users)
            return {"message": "PIN reset successfully. Sign in using your new PIN."}

    def close_account(self, account_no, allow_blocked=False):
        """Soft-close a zero-balance account and retain its audit history."""
        with self._lock:
            users = self._read_users()
            user = users.get(str(account_no))
            if not user or self._is_true(user.get("closed")):
                raise ATMError("Account not found.")
            if self._is_true(user.get("blocked")) and not allow_blocked:
                raise ATMError("This account is blocked. Contact the administrator.")
            if round(float(user["balance"]), 2) != 0:
                raise ATMError("Withdraw or transfer your remaining balance before closing this account.")
            user["closed"] = "True"
            transactions = self._read_transactions()
            self._add_transaction(transactions, account_no, "Account Closed", 0, 0)
            self._write_users(users)
            self._write_transactions(transactions)
            return {"message": "Account closed successfully. Transaction records are retained for audit."}

    def admin_summary(self):
        with self._lock:
            users = self._read_users()
            transactions = self._read_transactions()
            active = [u for u in users.values() if not self._is_true(u.get("closed"))]
            return {
                "total_accounts": len(active),
                "closed_accounts": len(users) - len(active),
                "blocked_accounts": sum(1 for u in active if self._is_true(u.get("blocked"))),
                "total_balance": round(sum(float(u["balance"]) for u in active), 2),
                "recent_transactions": list(reversed(transactions[-10:])),
            }

    def admin_list_accounts(self, query="", include_closed=False):
        with self._lock:
            users = self._read_users()
            query = str(query or "").strip().lower()
            results = []
            for user in users.values():
                closed = self._is_true(user.get("closed"))
                if closed and not include_closed:
                    continue
                searchable = " ".join([
                    user.get("account_no", ""), user.get("name", ""),
                    user.get("email", ""), user.get("mobile", ""),
                ]).lower()
                if query and query not in searchable:
                    continue
                results.append({
                    "account_no": user["account_no"], "name": user["name"],
                    "email": user.get("email", ""), "mobile": user.get("mobile", ""),
                    "balance": float(user["balance"]),
                    "blocked": self._is_true(user.get("blocked")), "closed": closed,
                })
            return results

    def admin_set_blocked(self, account_no, blocked=True):
        with self._lock:
            users = self._read_users()
            if str(account_no) not in users or self._is_true(users[str(account_no)].get("closed")):
                raise ATMError("Account not found.")
            users[str(account_no)]["blocked"] = "True" if blocked else "False"
            users[str(account_no)]["failed_attempts"] = "0"
            self._write_users(users)
            return {"message": "Account blocked." if blocked else "Account unblocked."}

    def admin_account_statement(self, account_no):
        return self.full_statement(account_no, allow_closed=True)
