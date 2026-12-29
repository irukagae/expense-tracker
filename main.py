from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Query, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import Base, engine
from routers import expenses, users
from routers.expenses import find_expense
from routers.users import DbSession, PositiveId, fetch_expenses, find_user
from schemas import ExpenseResponse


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

app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)


# API routers

app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(expenses.router, prefix="/api/expenses", tags=["expenses"])


# Original JSON URLs

app.add_api_route(
    "/expenses",
    expenses.list_expenses,
    methods=["GET"],
    response_model=list[ExpenseResponse],
    include_in_schema=False,
    name="expenses_list_alias",
)

app.add_api_route(
    "/expenses/{expense_id}",
    expenses.get_expense,
    methods=["GET"],
    response_model=ExpenseResponse,
    include_in_schema=False,
    name="expense_detail_alias",
)


# HTML pages

@app.get("/", response_class=HTMLResponse, include_in_schema=False, name="home")
async def home(request: Request, db: DbSession):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"expenses": await fetch_expenses(db)},
    )


@app.get(
    "/view/expenses/{expense_id}",
    response_class=HTMLResponse,
    include_in_schema=False,
    name="expense_page",
)
async def expense_page(request: Request, expense_id: PositiveId, db: DbSession):
    return templates.TemplateResponse(
        request=request,
        name="expense.html",
        context={"expense": await find_expense(db, expense_id)},
    )


@app.get("/expense", include_in_schema=False, name="expense")
async def expense_shortcut(
    request: Request,
    expense_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
):
    if expense_id is None:
        return RedirectResponse(url=request.url_for("home"))

    return RedirectResponse(
        url=request.url_for("expense_page", expense_id=expense_id)
    )


@app.get(
    "/users/{user_id}/expenses",
    response_class=HTMLResponse,
    include_in_schema=False,
    name="user_expenses_page",
)
async def user_expenses_page(request: Request, user_id: PositiveId, db: DbSession):
    user = await find_user(db, user_id)
    return templates.TemplateResponse(
        request=request,
        name="user_expenses.html",
        context={"user": user, "expenses": await fetch_expenses(db, user_id=user.id)},
    )


@app.get("/login", include_in_schema=False)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"title": "Login"})


@app.get("/register", include_in_schema=False)
async def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html", {"title": "Register"})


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