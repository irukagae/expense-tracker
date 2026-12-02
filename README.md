# Expense Tracker API

A Python backend project for tracking personal expenses and analysing spending habits, built with FastAPI.


## Project Status

🚧 Work in progress — features will be added as I progress through the course.

The feature list below describes the planned scope, not necessarily what is currently implemented.

## Planned Features

- User registration and login with JWT authentication
- Create, view, update, and delete expenses
- Restrict access so users can only manage their own expenses
- Filter expenses by category and date range
- Paginate expense lists
- View monthly spending summaries
- View spending breakdowns by category
- Analyse spending trends using pandas
- Automated API tests

## Tech Stack

| Tool | Purpose |
| --- | --- |
| Python | Backend development |
| FastAPI | API framework |
| Pydantic | Request and response validation |
| SQLAlchemy | Database models and queries |
| SQLite | Initial development database |
| PostgreSQL | Planned database for deployment |
| Alembic | Database migrations |
| pandas | Spending trend analysis |
| JWT | Token-based authentication |
| pytest | Automated testing |

## Expense Data

Each expense will contain:

| Field | Description |
| --- | --- |
| `id` | Unique expense identifier |
| `amount_paise` | Amount stored as an integer in paise |
| `category` | Expense category |
| `date` | Date the expense occurred |
| `note` | Optional description |
| `user_id` | Owner of the expense, added with authentication |

The initial version uses INR. For example, `15000` paise represents ₹150.00.

Example expense:

```json
{
  "id": 1,
  "amount_paise": 15000,
  "category": "food",
  "date": "2026-11-01",
  "note": "Lunch"
}
```

## Planned API Routes

Route names may change as the project develops.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/auth/register` | Register a user |
| POST | `/auth/login` | Log in and receive an access token |
| GET | `/expenses` | List the current user's expenses |
| POST | `/expenses` | Create an expense |
| GET | `/expenses/{expense_id}` | Retrieve an expense |
| PATCH | `/expenses/{expense_id}` | Update an expense |
| DELETE | `/expenses/{expense_id}` | Delete an expense |
| GET | `/analytics/monthly` | Return monthly totals and expense count |
| GET | `/analytics/categories` | Return spending grouped by category |
| GET | `/analytics/trends` | Return spending trends for a date range |

Expense and analytics routes will require authentication once authentication is implemented.

## Analytics Approach

- Use SQL aggregation for monthly totals and category breakdowns.
- Use pandas for time-series processing, filling missing dates, and rolling averages.
- Restrict all calculations to the authenticated user's expenses.
- Calculate summaries over the full requested date range, independently of list pagination.

## Getting Started

These instructions assume the application is defined as `app` in `main.py`.

### 1. Clone the repository

```bash
git clone <repository-url>
cd <repository-folder>
```

Replace the placeholders with this repository's URL and folder name.

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on macOS/Linux:

```bash
source .venv/bin/activate
```

### 3. Install FastAPI

For the initial API:

```bash
python -m pip install "fastapi[standard]"
```

Additional dependencies will be introduced as database, authentication, and analytics features are implemented.

### 4. Run the development server

```bash
fastapi dev main.py
```

### 5. Explore the API

- Interactive documentation: http://127.0.0.1:8000/docs
- Expense endpoint: http://127.0.0.1:8000/expenses

If the application is still using temporary in-memory data, changes will be lost when the server restarts.

## Learning Roadmap

1. Set up FastAPI and return temporary expense data.
2. Add path parameters, validation, and error handling.
3. Define request and response schemas with Pydantic.
4. Store expenses using SQLAlchemy.
5. Complete expense CRUD operations.
6. Organise the application with routers.
7. Implement registration and JWT authentication.
8. Enforce expense ownership.
9. Add filtering and pagination.
10. Introduce PostgreSQL and Alembic migrations.
11. Build analytics endpoints using SQL and pandas.
12. Test the API and deploy it.

## Possible Future Extensions

- A simple web interface using Jinja2 templates
- Receipt image uploads
- Password reset by email
- CSV import and export
- Monthly budgets
- Recurring expenses

## Learning Resource

[Corey Schafer — FastAPI Tutorials](https://www.youtube.com/playlist?list=PL-osiE80TeTsak-c-QsVeg0YYG_0TeyXI)