"""Create all tables from the ORM models (alternative to running database/schema.sql).

Usage:  python -m scripts.init_db
For MySQL the database itself must exist (CREATE DATABASE smart_inventory;) or run schema.sql.
"""
from app.db.database import Base, engine
import app.models  # noqa: F401  (registers all tables)


def main() -> None:
    Base.metadata.create_all(engine)
    print("[OK] All tables created.")


if __name__ == "__main__":
    main()
