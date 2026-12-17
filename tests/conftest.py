"""Test fixtures. Uses an isolated SQLite database so MySQL is not required to run tests."""
import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DB_URL"] = f"sqlite:///{_tmp}"
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-0123456789"
os.environ["APP_ENV"] = "test"
_uploads = Path(tempfile.mkdtemp()) / "products"
os.environ["UPLOADS_PATH"] = str(_uploads)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.security import hash_password  # noqa: E402
from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Category, Product, Supplier, User  # noqa: E402
from app.services import auth_service  # noqa: E402

PASSWORDS = {"admin": "Admin@123", "manager": "Manager@123", "sales": "Sales@123"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    auth_service.reset_lockouts()
    for f in _uploads.glob("*"):
        f.unlink()
    with SessionLocal() as db:
        db.add_all([
            User(full_name="Admin", email="admin@t.com", password_hash=hash_password(PASSWORDS["admin"]), role="admin"),
            User(full_name="Manager", email="manager@t.com", password_hash=hash_password(PASSWORDS["manager"]), role="inventory_manager"),
            User(full_name="Seller", email="sales@t.com", password_hash=hash_password(PASSWORDS["sales"]), role="sales_employee"),
        ])
        cat = Category(category_name="Test Cat")
        sup = Supplier(supplier_name="Test Supplier", lead_time_days=5)
        db.add_all([cat, sup])
        db.flush()
        db.add(Product(product_name="Widget", sku="WID-1", category_id=cat.category_id,
                       supplier_id=sup.supplier_id, purchase_price=2, selling_price=5,
                       current_stock=50, minimum_stock=10))
        db.commit()
    yield


def make_client(role: str) -> TestClient:
    c = TestClient(app)
    email = {"admin": "admin@t.com", "manager": "manager@t.com", "sales": "sales@t.com"}[role]
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORDS[role]})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def admin():
    return make_client("admin")


@pytest.fixture
def manager():
    return make_client("manager")


@pytest.fixture
def sales():
    return make_client("sales")


@pytest.fixture
def anon():
    return TestClient(app)
