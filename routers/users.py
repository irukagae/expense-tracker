from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from auth import (
    CurrentUser,
    create_token_access,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from config import settings
from database import get_db
from email_utils import send_password_reset_email
from models import Expense, PasswordResetToken, User
from schemas import (
    ChangePasswordRequest,
    ExpenseResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    Token,
    UserCreate,
    UserPrivate,
    UserPublic,
    UserUpdate,
)


router = APIRouter()

DbSession = Annotated[AsyncSession, Depends(get_db)]
PositiveId = Annotated[int, Path(gt=0, le=2**63 - 1)]
PageNumber = Annotated[int, Query(ge=1, le=2**31 - 1)]
PAGE_SIZE = 10


# Database lookups

async def find_user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


async def fetch_expenses(db: AsyncSession, user_id: int, page: int):
    statement = (
        select(Expense)
        .options(joinedload(Expense.author))
        .where(Expense.user_id == user_id)
        .order_by(Expense.date.desc(), Expense.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE + 1)
    )
    rows = (await db.scalars(statement)).all()
    if page > 1 and not rows:
        raise HTTPException(status_code=404, detail="Expense page not found")
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE


# User API

@router.post("", response_model=UserPrivate, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, db: DbSession):
    result = await db.execute(
        select(User.id).where(func.lower(User.username) == data.username.lower())
    )
    if result.scalars().first() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists",
        )

    result = await db.execute(
        select(User.id).where(func.lower(User.email) == data.email.lower())
    )
    if result.scalars().first() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists",
        )

    user = User(
        username=data.username,
        email=data.email.lower(),
        password_hash=hash_password(data.password),
    )
    db.add(user)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists",
        ) from None

    await db.refresh(user)
    return user


@router.post("/token", response_model=Token)
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
):
    result = await db.execute(
        select(User).where(func.lower(User.username) == form_data.username.lower())
    )
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_token_access(
        data={"sub": str(user.id)},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    return Token(access_token=access_token, token_type="bearer")


@router.get("/me", response_model=UserPrivate)
async def get_current_user(current_user: CurrentUser):
    return current_user


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    request_data: ForgotPasswordRequest,
    background_task: BackgroundTasks,
    db: DbSession,
):
    user = await db.scalar(
        select(User).where(func.lower(User.email) == request_data.email.lower())
    )
    if user:
        await db.execute(
            sql_delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        )

        token = generate_reset_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_reset_token(token),
                expires_at=datetime.now(UTC) + timedelta(minutes=settings.reset_token_expire_minutes),
            )
        )
        await db.commit()

        background_task.add_task(
            send_password_reset_email, to_email=user.email, username=user.username, token=token
        )

    return {"message": "If an account exists with this email, you will receive password reset instructions."}


@router.post("/reset-password", status_code=status.HTTP_200_OK)
async def reset_password(request_data: ResetPasswordRequest, db: DbSession):
    # Only the request that deletes a valid token gets its user ID.
    user_id = await db.scalar(
        sql_delete(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == hash_reset_token(request_data.token),
            PasswordResetToken.expires_at > datetime.now(UTC),
        )
        .returning(PasswordResetToken.user_id)
    )
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user.password_hash = hash_password(request_data.new_password)
    await db.execute(
        sql_delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
    )
    await db.commit()

    return {"message": "Password reset successful"}


@router.patch("/me/password", status_code=status.HTTP_200_OK)
async def change_password(
    password_data: ChangePasswordRequest,
    current_user: CurrentUser,
    db: DbSession,
):
    if not verify_password(password_data.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    current_user.password_hash = hash_password(password_data.new_password)
    await db.execute(
        sql_delete(PasswordResetToken).where(PasswordResetToken.user_id == current_user.id)
    )
    await db.commit()

    return {"message": "Password changed successfully"}


@router.get("/{user_id}", response_model=UserPublic)
async def get_user(user_id: PositiveId, db: DbSession):
    return await find_user(db, user_id)


@router.get("/{user_id}/expenses", response_model=list[ExpenseResponse])
async def get_user_expenses(
    user_id: PositiveId,
    current_user: CurrentUser,
    db: DbSession,
    page: PageNumber = 1,
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this user's expenses",
        )

    items, _ = await fetch_expenses(db, current_user.id, page)
    return items


@router.patch("/{user_id}", response_model=UserPrivate)
async def update_user(
    user_id: PositiveId,
    current_user: CurrentUser,
    user_update: UserUpdate,
    db: DbSession,
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to edit this user",
        )

    if user_update.username is not None and user_update.username.lower() != current_user.username.lower():
        result = await db.execute(
            select(User.id).where(func.lower(User.username) == user_update.username.lower())
        )
        if result.scalars().first() is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists",
            )

    if user_update.email is not None and user_update.email.lower() != current_user.email.lower():
        result = await db.execute(
            select(User.id).where(func.lower(User.email) == user_update.email.lower())
        )
        if result.scalars().first() is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already exists",
            )

        await db.execute(
            sql_delete(PasswordResetToken).where(PasswordResetToken.user_id == current_user.id)
        )

    update_data = user_update.model_dump(exclude_unset=True)
    if "email" in update_data:
        update_data["email"] = update_data["email"].lower()

    for field, value in update_data.items():
        setattr(current_user, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists",
        ) from None

    await db.refresh(current_user)
    return current_user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: PositiveId, current_user: CurrentUser, db: DbSession):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this user",
        )

    await db.delete(current_user)
    await db.commit()