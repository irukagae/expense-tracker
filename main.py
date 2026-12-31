from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import OAuth2PasswordBearer
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from auth import get_current_user
from database import Base, engine
from models import User
from routers import expenses, users
from routers.expenses import find_owned_expense
from routers.users import DbSession, PageNumber, PositiveId, fetch_expenses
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

app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(expenses.router, prefix="/api/expenses", tags=["expenses"])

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


# Normal browser navigation does not send the token stored in sessionStorage.
# The first request gets an empty page. The second carries the bearer token.
page_token = OAuth2PasswordBearer(tokenUrl="api/users/token", auto_error=False)


async def get_page_user(
    token: Annotated[str | None, Depends(page_token)],
    db: DbSession,
) -> User | None:
    if token is None:
        return None

    return await get_current_user(token=token, db=db)


PageUser = Annotated[User | None, Depends(get_page_user)]


def render_private_page(request: Request, name: str, **context):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=context,
        headers={"Cache-Control": "private, no-store", "Vary": "Authorization"},
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False, name="home")
async def home(request: Request, user: PageUser, db: DbSession, page: PageNumber = 1):
    if user is None:
        return render_private_page(request, "layout.html", load_private_page=True)

    items, has_next = await fetch_expenses(db, user.id, page)
    return render_private_page(
        request,
        "home.html",
        expenses=items,
        page=page,
        has_next=has_next,
    )


@app.get(
    "/view/expenses/{expense_id}",
    response_class=HTMLResponse,
    include_in_schema=False,
    name="expense_page",
)
async def expense_page(request: Request, expense_id: PositiveId, user: PageUser, db: DbSession):
    if user is None:
        return render_private_page(request, "layout.html", load_private_page=True)

    expense = await find_owned_expense(db, expense_id, user.id)
    return render_private_page(request, "expense.html", expense=expense)


@app.get("/expense", include_in_schema=False, name="expense")
async def expense_shortcut(
    request: Request,
    expense_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
):
    if expense_id is None:
        return RedirectResponse(url=request.url_for("home"))

    return RedirectResponse(url=request.url_for("expense_page", expense_id=expense_id))


@app.get(
    "/users/{user_id}/expenses",
    response_class=HTMLResponse,
    include_in_schema=False,
    name="user_expenses_page",
)
async def user_expenses_page(
    request: Request,
    user_id: PositiveId,
    user: PageUser,
    db: DbSession,
    page: PageNumber = 1,
):
    if user is None:
        return render_private_page(request, "layout.html", load_private_page=True)

    if user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only view your own expenses.")

    items, has_next = await fetch_expenses(db, user.id, page)
    return render_private_page(
        request,
        "user_expenses.html",
        user=user,
        expenses=items,
        page=page,
        has_next=has_next,
    )


@app.get("/account", response_class=HTMLResponse, include_in_schema=False)
async def account_page(request: Request, user: PageUser):
    if user is None:
        return render_private_page(request, "layout.html", load_private_page=True)

    return render_private_page(request, "account.html", user=user)


@app.get("/forgot-password", include_in_schema=False)
async def forgot_password_page(request: Request):
    return templates.TemplateResponse(request, "forgot_password.html", {"title": "Forgot Password"})

@app.get("/reset-password", include_in_schema=False)
async def reset_password_page(request: Request):
    response = templates.TemplateResponse(request, "reset_password.html", {"title": "Reset Password"})
    response.headers["Referrer-Policy"] = "no-referrer"

    return response


@app.get("/login", include_in_schema=False)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"title": "Login"})


@app.get("/register", include_in_schema=False)
async def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html", {"title": "Register"})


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
        headers={"Cache-Control": "no-store", **(exc.headers or {})},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    if is_api_request(request):
        return await request_validation_exception_handler(request, exc)

    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": 422, "message": "Enter a valid ID or page number."},
        status_code=422,
    )