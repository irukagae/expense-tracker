from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.exception_handlers import (http_exception_handler, request_validation_exception_handler)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from starlette import status
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import Base, engine, get_db
from models import Expense, User
from schemas import ExpenseCreate, ExpenseResponse, UserCreate, UserResponse, ExpenseUpdate, UserUpdate


# Importing User and Expense above registers both tables with Base.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Expense Tracker")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

DbSession = Annotated[Session, Depends(get_db)]
PositiveId = Annotated[int, PathParam(gt=0, le=2**63 - 1)]


# Database lookups

def find_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user

def find_expense(db: Session, expense_id: int) -> Expense:
    expense = db.get(Expense, expense_id, options=[joinedload(Expense.author)])
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return expense

def fetch_expenses(db: Session, user_id: int | None = None):
    # Load the owner with each expense so displaying names takes one query.
    statement = select(Expense).options(joinedload(Expense.author))

    if user_id is not None:
        statement = statement.where(Expense.user_id == user_id)

    statement = statement.order_by(Expense.date.desc(), Expense.id.desc())
    return db.scalars(statement).all()

# User API

@app.post("/api/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DbSession):
    if db.scalar(select(User.id).where(User.username == data.username)) is not None:
        raise HTTPException(status_code=400, detail="Username already exists")

    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        raise HTTPException(status_code=400, detail="Email already exists")

    user = User(username=data.username, email=data.email)
    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        # Also handles two requests trying to create the same user at once.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Username or email already exists"
        ) from None

    db.refresh(user)
    return user

@app.get("/api/users/{user_id}", response_model=UserResponse)
def get_user(user_id: PositiveId, db: DbSession):
    return find_user(db, user_id)

@app.get("/api/users/{user_id}/expenses", response_model=list[ExpenseResponse])
def get_user_expenses(user_id: PositiveId, db: DbSession):
    find_user(db, user_id)
    return fetch_expenses(db, user_id=user_id)

@app.patch("/api/users/{user_id}", response_model=UserResponse)
def update_user(user_id: PositiveId, user_update: UserUpdate, db: DbSession):
    result = db.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if user_update.username is not None and user_update.username != user.username:
        result = db.execute(select(User).where(User.username == user_update.username))
        existing_user = result.scalars().first()
        if existing_user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    if user_update.email is not None and user_update.email != user.email:
        result = db.execute(select(User).where(User.email == user_update.email))
        existing_email = result.scalars().first()
        if existing_email:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists")

    update_data = user_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Username or email already exists"
        ) from None

    db.refresh(user)

    return user

@app.delete("/api/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: PositiveId, db: DbSession):
    result = db.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    db.delete(user)
    db.commit()

# Expense API

@app.post("/api/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(data: ExpenseCreate, db: DbSession):
    if data.user_id > 2**63 - 1:
        raise HTTPException(status_code=404, detail="User not found")

    owner = find_user(db, data.user_id)
    expense = Expense(
        amount=data.amount,
        category=data.category,
        note=data.note,
        author=owner,
    )

    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense

@app.get("/expenses", response_model=list[ExpenseResponse], include_in_schema=False)
@app.get("/api/expenses", response_model=list[ExpenseResponse])
def list_expenses(db: DbSession):
    return fetch_expenses(db)

@app.get("/expenses/{expense_id}", response_model=ExpenseResponse, include_in_schema=False)
@app.get("/api/expenses/{expense_id}", response_model=ExpenseResponse)
def get_expense(expense_id: PositiveId, db: DbSession):
    return find_expense(db, expense_id)

@app.put("/api/expenses/{expense_id}", response_model=ExpenseResponse)
def update_expense_full(expense_id: PositiveId, expense_data: ExpenseCreate, db: DbSession):
    result = db.execute(select(Expense).where(Expense.id == expense_id))
    expense = result.scalars().first()

    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")

    if expense_data.user_id != expense.user_id:
        if expense_data.user_id > 2**63 - 1:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        result = db.execute(select(User).where(User.id == expense_data.user_id))
        user = result.scalars().first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        expense.user_id = user.id

    expense.amount = expense_data.amount
    expense.category = expense_data.category
    expense.note = expense_data.note

    db.commit()
    db.refresh(expense)

    return expense

@app.patch("/api/expenses/{expense_id}", response_model=ExpenseResponse)
def update_expense_partial(expense_id: PositiveId, expense_data: ExpenseUpdate, db: DbSession):
    result = db.execute(select(Expense).where(Expense.id == expense_id))
    expense = result.scalars().first()

    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")

    update_data = expense_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(expense, field, value)

    db.commit()
    db.refresh(expense)

    return expense

@app.delete("/api/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: PositiveId, db: DbSession):
    result = db.execute(select(Expense).where(Expense.id == expense_id))
    expense = result.scalars().first()

    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")

    db.delete(expense)
    db.commit()

# HTML pages

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, db: DbSession):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"expenses": fetch_expenses(db)},
    )

@app.get("/view/expenses/{expense_id}", response_class=HTMLResponse, include_in_schema=False)
def expense_page(request: Request, expense_id: PositiveId, db: DbSession):
    return templates.TemplateResponse(
        request=request,
        name="expense.html",
        context={"expense": find_expense(db, expense_id)},
    )

@app.get("/users/{user_id}/expenses", response_class=HTMLResponse, include_in_schema=False)
def user_expenses_page(request: Request, user_id: PositiveId, db: DbSession):
    user = find_user(db, user_id)
    return templates.TemplateResponse(
        request=request,
        name="user_expenses.html",
        context={"user": user, "expenses": fetch_expenses(db, user_id=user.id)},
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