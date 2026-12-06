from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.exception_handlers import (http_exception_handler, request_validation_exception_handler)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException


app = FastAPI(title="Expense Tracker")

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Store money as whole paise. For example, 15000 paise is ₹150.00.
expenses = [
    {
        "id": 1,
        "amount_paise": 15000,
        "category": "food",
        "date": "2026-11-01",
        "note": "Lunch",
    },
    {
        "id": 2,
        "amount_paise": 6000,
        "category": "transport",
        "date": "2026-11-02",
        "note": "Bus fare",
    },
    {
        "id": 3,
        "amount_paise": 85000,
        "category": "groceries",
        "date": "2026-11-05",
        "note": "Weekly groceries",
    },
    {
        "id": 4,
        "amount_paise": 25000,
        "category": "food",
        "date": "2026-11-08",
        "note": "Dinner",
    },
    {
        "id": 5,
        "amount_paise": 39900,
        "category": "entertainment",
        "date": "2026-10-20",
        "note": "Streaming subscription",
    },
]

# Both detail routes use the same rule: the ID must be a positive integer.
ExpenseId = Annotated[int, PathParam(gt=0)]

def find_expense(expense_id: int):
    for expense in expenses:
        if expense["id"] == expense_id:
            return expense

    raise HTTPException(
        status_code=404,
        detail=f"Expense {expense_id} was not found.",
    )

# JSON routes
@app.get("/expenses", include_in_schema=False)
@app.get("/api/expenses")
def list_expenses():
    return expenses

@app.get("/expenses/{expense_id}", include_in_schema=False)
@app.get("/api/expenses/{expense_id}")
def get_expense(expense_id: ExpenseId):
    return find_expense(expense_id)

# HTML routes
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"expenses": expenses},
    )

@app.get("/view/expenses/{expense_id}", response_class=HTMLResponse)
def expense_page(request: Request, expense_id: ExpenseId):
    expense = find_expense(expense_id)

    return templates.TemplateResponse(
        request=request,
        name="expense.html",
        context={"expense": expense},
    )

# Error handling
def is_api_request(request: Request) -> bool:
    # /expenses is the original JSON route; /api is the new API prefix.
    first_segment = request.url.path.strip("/").split("/", 1)[0]
    return first_segment in {"api", "expenses"}

@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, exc: StarletteHTTPException):
    # This also catches a 404 when the URL itself doesn't exist.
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
        context={
            "status_code": 422,
            "message": "The expense ID must be a whole number greater than zero.",
        },
        status_code=422,
    )
