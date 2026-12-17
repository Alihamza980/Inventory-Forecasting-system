"""Upgrade an EXISTING (version 1) database to version 2 without losing any data.

Adds: tables customers, sale_returns, sale_return_items, audit_logs
      columns sales.customer_id, sale_items.unit_cost (back-filled), products.image_path

Safe to run more than once.      Usage:  python -m scripts.migrate_v2
"""
from sqlalchemy import inspect, text

import app.models  # noqa: F401
from app.db.database import Base, engine


def main() -> None:
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    is_sqlite = engine.dialect.name == "sqlite"

    # 1. new tables (create_all only creates the ones that are missing)
    Base.metadata.create_all(engine)
    created = sorted(set(inspect(engine).get_table_names()) - existing_tables)
    for t in created:
        print(f"[OK] created table {t}")

    def has_column(table: str, column: str) -> bool:
        return column in {c["name"] for c in inspect(engine).get_columns(table)}

    with engine.begin() as conn:
        if not has_column("products", "image_path"):
            conn.execute(text("ALTER TABLE products ADD COLUMN image_path VARCHAR(255) NULL"))
            print("[OK] added products.image_path")

        if not has_column("sale_items", "unit_cost"):
            conn.execute(text("ALTER TABLE sale_items ADD COLUMN unit_cost DECIMAL(10,2) NOT NULL DEFAULT 0.00"))
            conn.execute(text(
                "UPDATE sale_items SET unit_cost = (SELECT purchase_price FROM products "
                "WHERE products.product_id = sale_items.product_id) WHERE unit_cost = 0"))
            print("[OK] added sale_items.unit_cost and filled it from current product cost prices")

        if not has_column("sales", "customer_id"):
            conn.execute(text("ALTER TABLE sales ADD COLUMN customer_id INT NULL"))
            if not is_sqlite:
                conn.execute(text("ALTER TABLE sales ADD INDEX idx_sales_customer (customer_id)"))
                conn.execute(text(
                    "ALTER TABLE sales ADD CONSTRAINT fk_sales_customer FOREIGN KEY (customer_id) "
                    "REFERENCES customers(customer_id) ON DELETE SET NULL"))
            print("[OK] added sales.customer_id")

    print("\nMigration complete. You can now start the server.")


if __name__ == "__main__":
    main()
