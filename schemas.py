from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class UserBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=1, max_length=50)
    email: EmailStr = Field(max_length=100)

class UserCreate(UserBase):
    pass

class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

class ExpenseBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    amount: int = Field(gt=0, le=2**63 - 1, description="Amount in paise")
    category: str = Field(min_length=1, max_length=15)
    note: str | None = Field(default=None, min_length=3, max_length=100)

class ExpenseCreate(ExpenseBase):
    user_id: int = Field(gt=0)

class ExpenseResponse(ExpenseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    date: datetime
    author: UserResponse