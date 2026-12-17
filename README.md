# Smart Inventory & Demand Forecasting System

A browser-based inventory management system with **machine-learning demand forecasting**, built with
**Python · FastAPI · MySQL · HTML/CSS/JavaScript · scikit-learn**.
Developed as an intermediate-level university project for *Machine Learning* and
*Software Construction & Development*.

## Features

| Area | What it does |
|---|---|
| Authentication | JWT in an HttpOnly cookie, bcrypt password hashing, login lock-out after 5 failures, 3 roles (admin, inventory manager, sales employee) |
| Catalog | Products (SKU, prices, stock, minimum stock), categories, suppliers (with lead time) |
| Inventory | Stock levels, signed transaction ledger, manual adjustments with reasons, low/out-of-stock alerts, slow-moving detection |
| Sales | Point-of-sale screen, server-side pricing, stock deduction inside a DB transaction (no overselling), history, receipts, CSV import of historical data |
| Purchases | Purchase orders (pending → received / cancelled); receiving updates stock and cost price |
| AI forecasting | Trains Linear Regression + Random Forest (+ XGBoost if installed), picks the best, forecasts 7/30/90 days per product |
| Smart reorder | Reorder point, safety stock, suggested order quantity and cost per product, overstock detection, one-click "Order" |
| Analytics | Dashboard with revenue trend, top products, category share, actual-vs-forecast chart |
| Reports | Sales, inventory and forecast/reorder reports with on-screen preview, CSV and PDF export |
| ML extras | Model comparison (MAE / RMSE / MAPE), feature importance, K-Means product segmentation |
| **Returns & refunds** (v2) | Partial/full returns against a sale, exact refunds (no cent drift), stock goes back only for resalable items, return window for sales staff |
| **Profit & margin** (v2) | Profit uses the cost price *at the time of sale*; refunds deducted; profit by day, category and product; low-margin warnings |
| **Invoice PDF** (v2) | Professional invoice per sale (shop name, customer, items, total) |
| **Customers** (v2) | Customer records, picker in the POS, purchase history, total spent, favourite products |
| **Audit log** (v2) | Who changed what and when, with old → new values (admin only); passwords are never stored in the log |
| **Dark mode** (v2) | One-click toggle, remembered per browser, charts adapt |
| **Product pictures** (v2) | Upload JPG/PNG/WEBP (content-checked, max 2 MB), shown in lists and the POS |
| **Excel export** (v2) | `.xlsx` for every report (plus new Profit and Returns reports), CSV and PDF as before |

### Roles

| Capability | Admin | Inventory manager | Sales employee |
|---|:-:|:-:|:-:|
| Dashboard | full | full | own sales only |
| View products | ✔ | ✔ | ✔ |
| Add/edit products, categories, suppliers | ✔ | ✔ | – |
| Delete products, categories, suppliers | ✔ | – | – |
| Inventory, purchases, forecasting, reports | ✔ | ✔ | – |
| Record sales, customers, returns, invoices | ✔ | ✔ | ✔ (own sales only) |
| Profit & margin page | ✔ | ✔ | – |
| Audit log | ✔ | – | – |
| Manage users, import sales CSV | ✔ | – | – |

## Project structure

```
smart_inventory/
├── app/
│   ├── main.py              # FastAPI app, middleware, error handlers
│   ├── core/                # config, security (bcrypt/JWT), RBAC dependencies, exceptions
│   ├── db/                  # SQLAlchemy engine/session
│   ├── models/              # ORM models (one file per domain)
│   ├── schemas/             # Pydantic validation schemas
│   ├── routers/             # REST API endpoints + HTML page routes
│   ├── services/            # business logic (sales, purchases, forecasting, reports ...)
│   └── ml/                  # data_prep, features, models, evaluate, train, predict,
│                            # clustering, recommend, saved_models/
├── database/schema.sql      # MySQL schema (11 tables)
├── data/sample_sales.csv    # generated demo dataset
├── frontend/
│   ├── templates/           # Jinja2 pages (base layout + one file per page)
│   └── static/              # css/, js/ (common.js + js/pages/*), vendor/ (Bootstrap, Chart.js - offline)
├── scripts/                 # check_db, init_db, seed_data, create_admin
├── tests/                   # pytest suite (52 tests)
├── uploads/products/        # uploaded product pictures
├── requirements.txt  .env.example  .gitignore
```

Layering: **router → service → model**. Routers only handle HTTP; services hold business rules;
the `ml/` package has no web or database code, so it can be tested on its own.

## Setup (Windows + VS Code)

**Prerequisites:** Python 3.10+ (3.12 recommended), MySQL 8 (with MySQL Workbench), VS Code with the Python extension.

```powershell
# 1. open the project folder in VS Code, then in the terminal:
python -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt

# 2. create your settings file
copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"     # paste the output as SECRET_KEY in .env
#    then edit .env and set DB_PASSWORD to your MySQL root password

# 3. create the database and tables (either option)   [upgrading from v1? see UPGRADE_TO_V2.md instead]
mysql -u root -p < database/schema.sql          # option A (command line)
#    option B: open database/schema.sql in MySQL Workbench and run it (lightning icon)

# 4. verify the connection
python -m scripts.check_db                      # expect: [OK] ... [OK] All 11 tables are present.

# 5. load demo data (users, products, ~18 months of sales)
python -m scripts.seed_data --reset

# 6. start the server
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000** in your browser. API docs: http://127.0.0.1:8000/api/docs

In VS Code select the interpreter with `Ctrl+Shift+P → Python: Select Interpreter → .venv`.

### Demo logins (created by the seed script - change them!)

| Role | Email | Password |
|---|---|---|
| Admin | admin@smartinv.com | Admin@123 |
| Inventory manager | manager@smartinv.com | Manager@123 |
| Sales employee | sales@smartinv.com | Sales@123 |

To start with an empty system instead, skip step 5 and run `python -m scripts.create_admin`.

## Using the AI forecasting (demo walkthrough)

1. Sign in as **manager** → **AI Forecasting**.
2. Click **① Train model** (about 20-60 s). The page shows the winning model and its MAE / RMSE / MAPE; open *Model performance* for the comparison and feature importance.
3. Click **② Generate forecasts**. Pick any product and 7 / 30 / 90 days to see history vs prediction.
4. Open **Reorder recommendations**. Products that are out of stock, urgent, or below their reorder point are listed with a suggested order quantity. Click **Order** to pre-fill a purchase order.
5. Record sales (Sales page) or receive purchases and watch stock, alerts and the dashboard update. Re-train periodically as new sales accumulate.

## How the machine learning works

1. **Data**: daily units sold per product from `sales`/`sale_items` (today is excluded because it is incomplete). Days with no sales become 0 so the time series is continuous.
2. **Cleaning** (`ml/data_prep.py`): invalid dates, negative quantities and duplicates are dropped, missing discounts → 0.
3. **Features** (`ml/features.py`): day of week, month, weekend flag, cyclic month encoding, lags (1/7/14 days), rolling mean/sum (7/30 days), discount, price. All lag/rolling features use *past* days only (no leakage).
4. **Models** (`ml/models.py`): Linear Regression (baseline), Random Forest, optional XGBoost.
5. **Evaluation** (`ml/train.py`, `ml/evaluate.py`): chronological split (the most recent ≤60 days are held out; no shuffling). Models are compared with a **30-day recursive back-test**, i.e. they forecast the hold-out period *without seeing actual sales*, which is exactly how forecasts are used. One-step-ahead errors are also kept. The lowest-RMSE model wins and is re-trained on all data, then saved with joblib.
6. **Prediction** (`ml/predict.py`): recursive multi-step forecast; each predicted day feeds the next day's lag features. A sanity cap (2× recent peak) prevents drift.
7. **Reorder logic** (`ml/recommend.py`):
   * Safety stock = z · σ(daily demand) · √(lead time), z = 1.65 (95 % service level)
   * Reorder point = forecast demand during lead time + safety stock (never below the product's minimum stock)
   * Suggested order = forecast demand over the planning period + safety stock − stock − stock already on order
8. **K-Means** (`ml/clustering.py`) groups products into high / medium / slow-moving demand.

*Limitations (good viva points):* daily demand is sparse and noisy, so MAPE is high for slow items; forecasts do not know about holidays or price changes in the future; recursive forecasts lose accuracy the further ahead they go.

## Security measures

bcrypt hashing · JWT in HttpOnly, SameSite=Lax cookie · role checks on every API route (server-side, not just hidden buttons) · Pydantic validation on all input · SQLAlchemy parameterised queries (no SQL injection) · LIKE-wildcard escaping · output escaping in the UI (XSS) · strict Content-Security-Policy with all assets served locally · generic login errors and timing-equalised verification · login lock-out · server-side prices (client cannot change prices) · row locks to prevent overselling · CSV-formula-injection protection in exports · errors never leak stack traces.
Set `COOKIE_SECURE=true` and `APP_ENV=production` when serving over HTTPS.

## Tests

```powershell
pytest -q        # 52 tests, uses an isolated SQLite database - MySQL not required
```

Covers authentication, lock-out, RBAC, validation, stock integrity (overselling, purchase receiving), ML pipeline (leakage, training, forecasting, reorder maths), forecast API workflow and reports.

## REST API overview

`/api/auth` · `/api/users` · `/api/categories` · `/api/suppliers` · `/api/products` · `/api/inventory` (alerts, slow-moving, transactions, adjust) · `/api/sales` (+ `/import`) · `/api/purchases` (+ `/receive`, `/cancel`) · `/api/customers` · `/api/returns` · `/api/analytics/profit` · `/api/audit` · `/api/sales/{id}/invoice` · `/api/products/{id}/image` · `/api/dashboard/summary` · `/api/forecast` (model, train, generate, summary, overview, product/{id}, recommendations, segments) · `/api/reports/{sales|inventory|forecast|profit|returns}?format=json|csv|pdf|xlsx` · `/api/health`.
Full interactive documentation: `/api/docs`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ValidationError: SECRET_KEY field required` | `.env` is missing - copy `.env.example` and run commands from the project root |
| `Access denied for user` | wrong `DB_PASSWORD` in `.env` |
| `Unknown database 'smart_inventory'` | run `database/schema.sql` (step 3) |
| `Can't connect to MySQL server` | MySQL service isn't running (Windows: *Services → MySQL80 → Start*) |
| Login says "Too many failed attempts" | wait 15 minutes or restart the server |
| "No trained model found" | click **Train model** first, then **Generate forecasts** |
| "At least 60 days of sales history are required" | run the seed script or import a CSV (Sales → Import history) |
| Forecast looks stale | forecasts are snapshots - click **Generate forecasts** again after new sales |

## Notes / design decisions

* **Returns** do not change the ML training data: the sale still happened (it is real customer demand). Refunds are deducted from revenue and profit instead.
* **Profit** is accurate over time because every sale line stores the cost price at that moment (`sale_items.unit_cost`).
* The **audit entry is saved in the same database transaction** as the change it describes, so they succeed or fail together.
* Uploaded pictures are validated by their *content* (not the file name), renamed to a random name, and SVG is refused (script risk).
* For invoices keep `CURRENCY_SYMBOL` plain text such as `$` or `Rs` (PDF fonts do not contain every symbol).

* Deleting a product is a *soft delete* (`is_active = 0`) so historical sales stay intact; its SKU remains reserved.
* Stock can only change through sales, purchases and logged adjustments (never by editing a product), keeping the ledger consistent.
* The three tables beyond the original specification: `ml_model_runs` (model comparison history), plus the columns `suppliers.lead_time_days` and `sale_items.discount`.
* Seeded sales do not create individual inventory transactions (to keep seeding fast); transactions made through the app always do.
