from typing import Annotated
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from auth import create_token_access, hash_password, oauth2_scheme, verify_access_token, verify_password
from database import get_db
from models import Expense, User
from schemas import ExpenseResponse, UserCreate, UserPrivate, UserPublic, UserUpdate, Token
from config import settings


router = APIRouter()

DbSession = Annotated[AsyncSession, Depends(get_db)]
PositiveId = Annotated[int, Path(gt=0, le=2**63 - 1)]


# Database lookups

async def find_user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


async def fetch_expenses(db: AsyncSession, user_id: int | None = None):
    statement = select(Expense).options(joinedload(Expense.author))

    if user_id is not None:
        statement = statement.where(Expense.user_id == user_id)

    statement = statement.order_by(Expense.date.desc(), Expense.id.desc())
    result = await db.execute(statement)
    return result.scalars().all()


# User API

@router.post("", response_model=UserPrivate, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, db: DbSession):
    result = await db.execute(select(User.id).where(func.lower(User.username) == data.username.lower()))
    existing_user = result.scalars().first()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists",
        )

    result = await db.execute(select(User.email).where(func.lower(User.email) == data.email.lower()))
    existing_email = result.scalars().first()
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists",
        )

    user = User(username=data.username, email=data.email.lower(), password_hash=hash_password(data.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return user

@router.post("/token", response_model=Token)
async def login_for_access_token(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession):
    # look up user by email
    result = await db.execute(select(User).where(func.lower(User.username) == form_data.username.lower()))
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password",
                            headers={"WWW-Authenticate": "Bearer"})

    access_token_expire = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_token_access(data={"sub": str(user.id)}, expires_delta=access_token_expire)

    return Token(access_token=access_token, token_type="bearer")


@router.get("/me", response_model=UserPrivate)
async def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession):
    """Get the currently authenticated user"""

    user_id = verify_access_token(token)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})

    # validate user_id is a valid integer (defense against malformed JWT)
    try:
        user_id_int = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})

    result = await db.execute(select(User).where(User.id == user_id_int))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found",
                                    headers={"WWW-Authenticate": "Bearer"})

    return user


@router.get("/{user_id}", response_model=UserPublic)
async def get_user(user_id: PositiveId, db: DbSession):
    return await find_user(db, user_id)


@router.get("/{user_id}/expenses", response_model=list[ExpenseResponse])
async def get_user_expenses(user_id: PositiveId, db: DbSession):
    await find_user(db, user_id)
    return await fetch_expenses(db, user_id=user_id)


@router.patch("/{user_id}", response_model=UserPrivate)
async def update_user(user_id: PositiveId, user_update: UserUpdate, db: DbSession):
    user = await find_user(db, user_id)

    if user_update.username is not None and user_update.username.lower() != user.username.lower():
        result = await db.execute(select(User).where(func.lower(User.username) == user_update.username.lower()))
        existing_user = result.scalars().first()
        if existing_user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    if user_update.email is not None and user_update.email.lower() != user.email.lower():
        result = await db.execute(select(User).where(func.lower(User.email) == user_update.email.lower()))
        existing_email = result.scalars().first()
        if existing_email:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists")

    update_data = user_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    await db.refresh(user)

    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: PositiveId, db: DbSession):
    user = await find_user(db, user_id)
    await db.delete(user)
    await db.commit()