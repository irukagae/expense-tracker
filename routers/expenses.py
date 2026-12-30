from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from auth import CurrentUser
from models import Expense
from routers.users import DbSession, PageNumber, PositiveId, fetch_expenses
from schemas import ExpenseCreate, ExpenseResponse, ExpenseUpdate


router = APIRouter()


# Database lookups

async def find_expense(db: AsyncSession, expense_id: int) -> Expense:
    statement = (
        select(Expense)
        .options(joinedload(Expense.author))
        .where(Expense.id == expense_id)
    )
    result = await db.execute(statement)
    expense = result.scalars().first()

    if expense is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense not found",
        )

    return expense


async def find_owned_expense(
    db: AsyncSession,
    expense_id: int,
    user_id: int,
) -> Expense:
    expense = await find_expense(db, expense_id)

    if expense.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this expense",
        )

    return expense


# Expense API

@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def create_expense(data: ExpenseCreate, current_user: CurrentUser, db: DbSession):
    expense = Expense(
        amount=data.amount,
        category=data.category,
        note=data.note,
        author=current_user,
    )

    db.add(expense)
    await db.commit()
    return await find_expense(db, expense.id)


@router.get("", response_model=list[ExpenseResponse])
async def list_expenses(current_user: CurrentUser, db: DbSession, page: PageNumber = 1):
    items, _ = await fetch_expenses(db, current_user.id, page)
    return items


@router.get("/{expense_id}", response_model=ExpenseResponse)
async def get_expense(expense_id: PositiveId, current_user: CurrentUser, db: DbSession):
    return await find_owned_expense(db, expense_id, current_user.id)


@router.put("/{expense_id}", response_model=ExpenseResponse)
async def update_expense_full(
    expense_id: PositiveId,
    current_user: CurrentUser,
    expense_data: ExpenseCreate,
    db: DbSession,
):
    expense = await find_owned_expense(db, expense_id, current_user.id)

    expense.amount = expense_data.amount
    expense.category = expense_data.category
    expense.note = expense_data.note

    await db.commit()
    return expense


@router.patch("/{expense_id}", response_model=ExpenseResponse)
async def update_expense_partial(
    expense_id: PositiveId,
    current_user: CurrentUser,
    expense_data: ExpenseUpdate,
    db: DbSession,
):
    expense = await find_owned_expense(db, expense_id, current_user.id)

    update_data = expense_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(expense, field, value)

    await db.commit()
    return expense


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_expense(
    expense_id: PositiveId,
    current_user: CurrentUser,
    db: DbSession,
):
    expense = await find_owned_expense(db, expense_id, current_user.id)

    await db.delete(expense)
    await db.commit()