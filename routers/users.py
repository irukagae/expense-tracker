from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database import get_db
from models import Expense, User
from schemas import ExpenseResponse, UserCreate, UserResponse, UserUpdate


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

@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, db: DbSession):
    existing_user = await db.scalar(
        select(User.id).where(User.username == data.username)
    )
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists",
        )

    existing_email = await db.scalar(
        select(User.id).where(User.email == data.email)
    )
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists",
        )

    user = User(username=data.username, email=data.email)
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


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(user_id: PositiveId, db: DbSession):
    return await find_user(db, user_id)


@router.get("/{user_id}/expenses", response_model=list[ExpenseResponse])
async def get_user_expenses(user_id: PositiveId, db: DbSession):
    await find_user(db, user_id)
    return await fetch_expenses(db, user_id=user_id)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(user_id: PositiveId, user_update: UserUpdate, db: DbSession):
    user = await find_user(db, user_id)

    if user_update.username is not None and user_update.username != user.username:
        result = await db.execute(
            select(User).where(User.username == user_update.username)
        )
        existing_user = result.scalars().first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists",
            )

    if user_update.email is not None and user_update.email != user.email:
        result = await db.execute(
            select(User).where(User.email == user_update.email)
        )
        existing_email = result.scalars().first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already exists",
            )

    update_data = user_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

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


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: PositiveId, db: DbSession):
    user = await find_user(db, user_id)
    await db.delete(user)
    await db.commit()