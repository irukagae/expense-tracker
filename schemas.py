from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


Rupees = Annotated[
    Decimal,
    Field(
        gt=0,
        decimal_places=2,
        le=Decimal("92233720368547758.07"),
        description="Amount in rupees",
    ),
]


class UserBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=1, max_length=50)
    email: EmailStr = Field(max_length=100)


class UserCreate(UserBase):
    password: str = Field(min_length=8)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str

class UserPrivate(UserPublic):
    email: EmailStr


class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = Field(default=None, max_length=100)

    @field_validator("username", "email")
    @classmethod
    def check_user_fields(cls, value):
        if value is None:
            raise ValueError("Username and email cannot be null")
        return value

class Token(BaseModel):
    access_token: str
    token_type: str


class ExpenseBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    amount: Rupees
    category: str = Field(min_length=1, max_length=15)
    note: str | None = Field(default=None, min_length=3, max_length=100)


class ExpenseCreate(ExpenseBase):
    pass


class ExpenseUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    amount: Rupees | None = Field(default=None, description="Amount in rupees")
    category: str | None = Field(default=None, min_length=1, max_length=15)
    note: str | None = Field(default=None, min_length=3, max_length=100)

    @field_validator("amount", "category")
    @classmethod
    def check_expense_fields(cls, value):
        if value is None:
            raise ValueError("Amount and category cannot be null")
        return value


class ExpenseResponse(ExpenseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    date: datetime
    author: UserPublic


class ForgotPasswordRequest(BaseModel):
    email: EmailStr = Field(max_length=120)


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)

