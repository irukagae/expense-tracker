from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from starlette import status
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import Base, engine, get_db
from models import Expense, User
from schemas import (
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan, title="Expense Tracker")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

DbSession = Annotated[AsyncSession, Depends(get_db)]
PositiveId = Annotated[int, PathParam(gt=0, le=2**63 - 1)]


# Database lookups

async def find_user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


async def find_expense(db: AsyncSession, expense_id: int) -> Expense:
    # The API response and expense page both read expense.author.
    statement = (
        select(Expense)
        .options(joinedload(Expense.author))
        .where(Expense.id == expense_id)
    )
    result = await db.execute(statement)
    expense = result.scalars().first()

    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return expense


async def fetch_expenses(db: AsyncSession, user_id: int | None = None):
    statement = select(Expense).options(joinedload(Expense.author))

    if user_id is not None:
        statement = statement.where(Expense.user_id == user_id)

    statement = statement.order_by(Expense.date.desc(), Expense.id.desc())
    result = await db.execute(statement)
    return result.scalars().all()


# User API

@app.post("/api/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, db: DbSession):
    existing_user = await db.scalar(select(User.id).where(User.username == data.username))
    if existing_user is not None:
        raise HTTPException(status_code=400, detail="Username already exists")

    existing_email = await db.scalar(select(User.id).where(User.email == data.email))
    if existing_email is not None:
        raise HTTPException(status_code=400, detail="Email already exists")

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


@app.get("/api/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: PositiveId, db: DbSession):
    return await find_user(db, user_id)


@app.get("/api/users/{user_id}/expenses", response_model=list[ExpenseResponse])
async def get_user_expenses(user_id: PositiveId, db: DbSession):
    await find_user(db, user_id)
    return await fetch_expenses(db, user_id=user_id)


@app.patch("/api/users/{user_id}", response_model=UserResponse)
async def update_user(user_id: PositiveId, user_update: UserUpdate, db: DbSession):
    user = await find_user(db, user_id)

    if user_update.username is not None and user_update.username != user.username:
        result = await db.execute(select(User).where(User.username == user_update.username))
        existing_user = result.scalars().first()
        if existing_user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    if user_update.email is not None and user_update.email != user.email:
        result = await db.execute(select(User).where(User.email == user_update.email))
        existing_email = result.scalars().first()
        if existing_email:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists")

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


@app.delete("/api/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: PositiveId, db: DbSession):
    user = await find_user(db, user_id)
    await db.delete(user)
    await db.commit()


# Expense API

@app.post("/api/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def create_expense(data: ExpenseCreate, db: DbSession):
    if data.user_id > 2**63 - 1:
        raise HTTPException(status_code=404, detail="User not found")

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


@app.get("/expenses", response_model=list[ExpenseResponse], include_in_schema=False)
@app.get("/api/expenses", response_model=list[ExpenseResponse])
async def list_expenses(db: DbSession):
    return await fetch_expenses(db)


@app.get("/expenses/{expense_id}", response_model=ExpenseResponse, include_in_schema=False)
@app.get("/api/expenses/{expense_id}", response_model=ExpenseResponse)
async def get_expense(expense_id: PositiveId, db: DbSession):
    return await find_expense(db, expense_id)


@app.put("/api/expenses/{expense_id}", response_model=ExpenseResponse)
async def update_expense_full(expense_id: PositiveId, expense_data: ExpenseCreate, db: DbSession):
    expense = await find_expense(db, expense_id)

    if expense_data.user_id != expense.user_id:
        if expense_data.user_id > 2**63 - 1:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        # Update the relationship too, so the response contains the new author.
        expense.author = await find_user(db, expense_data.user_id)

    expense.amount = expense_data.amount
    expense.category = expense_data.category
    expense.note = expense_data.note

    await db.commit()
    return expense


@app.patch("/api/expenses/{expense_id}", response_model=ExpenseResponse)
async def update_expense_partial(expense_id: PositiveId, expense_data: ExpenseUpdate, db: DbSession):
    expense = await find_expense(db, expense_id)

    update_data = expense_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(expense, field, value)

    await db.commit()
    return expense


@app.delete("/api/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_expense(expense_id: PositiveId, db: DbSession):
    expense = await find_expense(db, expense_id)
    await db.delete(expense)
    await db.commit()


# HTML pages

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home(request: Request, db: DbSession):
    expenses = await fetch_expenses(db)
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"expenses": expenses},
    )


@app.get("/view/expenses/{expense_id}", response_class=HTMLResponse, include_in_schema=False)
async def expense_page(request: Request, expense_id: PositiveId, db: DbSession):
    expense = await find_expense(db, expense_id)
    return templates.TemplateResponse(
        request=request,
        name="expense.html",
        context={"expense": expense},
    )


@app.get("/users/{user_id}/expenses", response_class=HTMLResponse, include_in_schema=False)
async def user_expenses_page(request: Request, user_id: PositiveId, db: DbSession):
    user = await find_user(db, user_id)
    expenses = await fetch_expenses(db, user_id=user.id)
    return templates.TemplateResponse(
        request=request,
        name="user_expenses.html",
        context={"user": user, "expenses": expenses},
    )


# Error handling

def is_api_request(request: Request) -> bool:
    first_segment = request.url.path.strip("/").split("/", 1)[0]
    return first_segment in {"api", "expenses"}


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, exc: StarletteHTTPException):
    if is_api_request(request):
        return await http_exception_handler(request, exc)

    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": exc.status_code, "message": exc.detail},
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    if is_api_request(request):
        return await request_validation_exception_handler(request, exc)

    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": 422, "message": "Enter a valid positive integer ID."},
        status_code=422,
    )