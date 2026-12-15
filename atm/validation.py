"""Shared input normalization and validation for customer contact details."""

import re

_GMAIL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*@gmail\.com$", re.IGNORECASE)
_INDIAN_MOBILE_PATTERN = re.compile(r"^[6-9]\d{9}$")


def normalize_gmail_address(value: object) -> str:
    """Return a normalized Gmail address or raise ValueError.

    Only the exact gmail.com domain is accepted. The local part may contain
    letters, digits, dots, underscores, plus signs, and hyphens.
    """
    if not isinstance(value, str):
        raise ValueError("Enter a valid Gmail email address ending with @gmail.com.")

    email = value.strip().lower()
    if len(email) > 120 or not _GMAIL_PATTERN.fullmatch(email):
        raise ValueError("Only Gmail email addresses ending with @gmail.com are allowed.")
    return email


def normalize_indian_mobile(value: object) -> str:
    """Normalize an Indian mobile number to 10 digits and validate it.

    Accepted input examples include 9876543210, +919876543210,
    919876543210, and 09876543210. The stored result is 9876543210.
    """
    if not isinstance(value, str):
        raise ValueError("Enter a valid Indian mobile number.")

    phone = re.sub(r"[\s()\-]", "", value)
    if phone.startswith("+91"):
        phone = phone[3:]
    elif phone.startswith("0091"):
        phone = phone[4:]
    elif phone.startswith("91") and len(phone) == 12:
        phone = phone[2:]
    elif phone.startswith("0") and len(phone) == 11:
        phone = phone[1:]

    if not _INDIAN_MOBILE_PATTERN.fullmatch(phone):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6, 7, 8 or 9.")
    return phone
