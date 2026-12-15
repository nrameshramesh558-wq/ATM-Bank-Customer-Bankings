"""Pydantic request models and input validation."""

import math
from pydantic import BaseModel, Field, field_validator

from atm.validation import normalize_gmail_address, normalize_indian_mobile


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(min_length=5, max_length=120)
    mobile: str = Field(min_length=10, max_length=20)
    pin: str = Field(min_length=4, max_length=4)
    opening_deposit: float = Field(gt=0, le=100000000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be blank.")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def valid_email(cls, value):
        return normalize_gmail_address(value)

    @field_validator("mobile", mode="before")
    @classmethod
    def valid_mobile(cls, value):
        return normalize_indian_mobile(value)

    @field_validator("pin")
    @classmethod
    def valid_pin(cls, value):
        if not value.isdigit():
            raise ValueError("PIN must contain digits only.")
        return value


class LoginRequest(BaseModel):
    account_no: str = Field(pattern=r"^\d{14}$")
    pin: str = Field(pattern=r"^\d{4}$")


class AdminLoginRequest(BaseModel):
    admin_key: str = Field(min_length=1, max_length=256)


class AmountRequest(BaseModel):
    account_no: str = Field(pattern=r"^\d{14}$")
    amount: float = Field(gt=0, le=100000000)

    @field_validator("amount")
    @classmethod
    def finite_amount(cls, value):
        if not math.isfinite(value):
            raise ValueError("Amount must be a finite number.")
        return value


class AmountOnlyRequest(BaseModel):
    amount: float = Field(gt=0, le=100000000)

    @field_validator("amount")
    @classmethod
    def finite_amount(cls, value):
        if not math.isfinite(value):
            raise ValueError("Amount must be a finite number.")
        return value


class TransferToRequest(AmountOnlyRequest):
    to_account: str = Field(pattern=r"^\d{14}$")


class TransferRequest(BaseModel):
    from_account: str = Field(pattern=r"^\d{14}$")
    to_account: str = Field(pattern=r"^\d{14}$")
    amount: float = Field(gt=0, le=100000000)

    @field_validator("amount")
    @classmethod
    def finite_amount(cls, value):
        if not math.isfinite(value):
            raise ValueError("Amount must be a finite number.")
        return value


class ChangePinRequest(BaseModel):
    account_no: str = Field(pattern=r"^\d{14}$")
    old_pin: str = Field(pattern=r"^\d{4}$")
    new_pin: str = Field(pattern=r"^\d{4}$")


class CustomerChangePinRequest(BaseModel):
    old_pin: str = Field(pattern=r"^\d{4}$")
    new_pin: str = Field(pattern=r"^\d{4}$")


class ForgotPinRequest(BaseModel):
    account_no: str = Field(pattern=r"^\d{14}$")
    email: str = Field(min_length=5, max_length=120)
    mobile: str = Field(min_length=10, max_length=20)
    new_pin: str = Field(pattern=r"^\d{4}$")

    @field_validator("email", mode="before")
    @classmethod
    def valid_recovery_email(cls, value):
        return normalize_gmail_address(value)

    @field_validator("mobile", mode="before")
    @classmethod
    def valid_recovery_mobile(cls, value):
        return normalize_indian_mobile(value)
