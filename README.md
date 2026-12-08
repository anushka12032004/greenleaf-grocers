# GreenLeaf Grocers - Inventory & Sales Management System

A Flask + SQLite web application that lets a grocery store manage products and stock, create bills with automatic stock deduction, get low-stock and expiry alerts, and see sales analytics (pandas + Plotly).

![Dashboard](docs/screenshots/02_dashboard.png)

## Features
- **Login with roles** - *admin* manages products, suppliers and reports; *cashier* can only bill and see own bills.
- **Products** - add, edit, delete, search, filter by category, low-stock filter, **CSV import / export**.
- **Billing** - multi-item bills, percentage discount, live total, automatic stock deduction (one transaction, rolled back on any error), **bill as PDF or CSV**, print.
- **Alerts** - low-stock (stock <= reorder level) and near-expiry (within 15 days) on the dashboard and reports.
- **Reports** - daily and monthly sales, top 10 products, category share, slow-moving products (no sales in 30 days), date-range selector, **revenue / quantity toggle**, CSV export of every report.
- **KPIs** - total revenue, average bill value, stock turnover, low-stock count, top category share.
- **Bonus** - 7-day sales forecast, Dockerfile, deployment file for Render.
- **Safe input handling** - negative or non-numeric quantities, invalid dates, discounts outside 0-100 and selling more than the stock are rejected with a friendly message; the app never crashes on bad input.

## Quick start
```bash
git clone <your-repo-url>
cd greenleaf-grocers
python -m venv .venv
.venv\Scripts\activate          # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python app.py                   # opens http://127.0.0.1:5000
```
On first start the app creates `instance/greenleaf.db` and fills it with **56 products, 8 suppliers and 650 sales over the last 180 days** (see `seed_data.py`). To rebuild the sample data: `python seed_data.py --reset`.

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Cashier | `cashier` | `cashier123` |

## Project structure
| File | Purpose |
|---|---|
| `app.py` | Flask application factory, error pages, startup seeding |
| `database.py` | SQLite connection and schema (keys, constraints, indexes) |
| `models.py` | Users, products, suppliers, billing (business logic and validation) |
| `routes.py` | Blueprints: auth, dashboard, products, billing, reports |
| `reports.py` | pandas analytics, KPIs, forecast, Plotly charts |
| `utils.py` | Validators, role decorators, bill PDF / CSV |
| `seed_data.py` | Sample data generator (random module, fixed seed) |
| `templates/`, `static/` | HTML pages and CSS |
| `tests/` | 26 pytest test cases |
| `docs/` | ER diagram, test report, screenshots, project report |

## Database design
Five tables: `users`, `suppliers`, `products`, `sales`, `sale_items`, with primary and foreign keys, CHECK constraints and indexes. See [docs/ER_DIAGRAM.md](docs/ER_DIAGRAM.md) (diagram and normalisation notes).

```mermaid
erDiagram
    USERS ||--o{ SALES : creates
    SALES ||--|{ SALE_ITEMS : contains
    PRODUCTS ||--o{ SALE_ITEMS : "sold as"
    SUPPLIERS ||--o{ PRODUCTS : supplies
```

## Tests
```bash
python -m pytest -v
```
26 test cases (login, billing, stock deduction, validation, CSV import, reports) run against a separate temporary database. See [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

## Screenshots
| | |
|---|---|
| ![Login](docs/screenshots/01_login.png) | ![Products](docs/screenshots/03_products.png) |
| ![Billing](docs/screenshots/04_billing.png) | ![Bill](docs/screenshots/05_bill.png) |
| ![Reports](docs/screenshots/06_reports_charts.png) | ![Cashier](docs/screenshots/07_cashier_home.png) |

## Deployment
- **Render (free):** New > Web Service > connect the repo. Build command `pip install -r requirements.txt`, start command `gunicorn "app:create_app()"` (also in `render.yaml`). Set `SECRET_KEY`. The free disk is temporary, so the sample data is recreated on every restart.
- **Docker:** `docker build -t greenleaf .` then `docker run -p 8000:8000 greenleaf`.

## Notes
- Money values have no currency symbol; prices are plain numbers.
- Stock turnover = units sold in the selected period / units currently in stock.
- Revenue in reports is net of the bill discount (the discount is shared across the bill's lines).
