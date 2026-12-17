"""Verify the MySQL connection and that all expected tables exist.

Run from the project root:  python -m scripts.check_db
"""
import sys

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import engine

EXPECTED_TABLES = {"customers", "sale_returns", "sale_return_items", "audit_logs", 
    "users", "categories", "suppliers", "products", "sales", "sale_items",
    "purchases", "purchase_items", "forecasts", "inventory_transactions",
    "ml_model_runs",
}


def main() -> int:
    try:
        with engine.connect() as conn:
            version = conn.execute(text("SELECT VERSION()")).scalar()
        print(f"[OK] Connected to database server {version}")
    except SQLAlchemyError as exc:
        print(f"[FAIL] Could not connect to the database:\n  {exc}")
        print("Check DB_HOST, DB_USER, DB_PASSWORD, DB_NAME in your .env file.")
        return 1

    missing = EXPECTED_TABLES - set(inspect(engine).get_table_names())
    if missing:
        print(f"[FAIL] Missing tables: {', '.join(sorted(missing))}")
        print("Run database/schema.sql in MySQL first (or: python -m scripts.init_db).")
        return 1
    print(f"[OK] All {len(EXPECTED_TABLES)} tables are present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
