from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from models import Expense
from routers.users import DbSession, PositiveId, fetch_expenses, find_user
from schemas import ExpenseCreate, ExpenseResponse, ExpenseUpdate


router = APIRouter()


# Database lookup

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


# Expense API

@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def create_expense(data: ExpenseCreate, db: DbSession):
    if data.user_id > 2**63 - 1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    owner = await find_user(db, data.user_id)

    expense = Expense(
        amount=data.amount,
        category=data.category,
        note=data.note,
        author=owner,
    )

    db.add(expense)
    await db.commit()
    return await find_expense(db, expense.id)


@router.get("", response_model=list[ExpenseResponse])
async def list_expenses(db: DbSession):
    return await fetch_expenses(db)


@router.get("/{expense_id}", response_model=ExpenseResponse)
async def get_expense(expense_id: PositiveId, db: DbSession):
    return await find_expense(db, expense_id)


@router.put("/{expense_id}", response_model=ExpenseResponse)
async def update_expense_full(
    expense_id: PositiveId,
    expense_data: ExpenseCreate,
    db: DbSession,
):
    expense = await find_expense(db, expense_id)

    if expense_data.user_id != expense.user_id:
        if expense_data.user_id > 2**63 - 1:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        expense.author = await find_user(db, expense_data.user_id)

    expense.amount = expense_data.amount
    expense.category = expense_data.category
    expense.note = expense_data.note

    await db.commit()
    return expense


@router.patch("/{expense_id}", response_model=ExpenseResponse)
async def update_expense_partial(
    expense_id: PositiveId,
    expense_data: ExpenseUpdate,
    db: DbSession,
):
    expense = await find_expense(db, expense_id)

    update_data = expense_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(expense, field, value)

    await db.commit()
    return expense


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_expense(expense_id: PositiveId, db: DbSession):
    expense = await find_expense(db, expense_id)
    await db.delete(expense)
    await db.commit()