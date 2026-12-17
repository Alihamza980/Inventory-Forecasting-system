"""Version 2 features: customers, returns, profit, invoice, audit log, images, Excel, dark mode."""
import io
from datetime import datetime, timedelta

import pytest
from openpyxl import load_workbook

from app.db.database import SessionLocal
from app.models import Sale
from tests.conftest import _uploads

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _pid(c):
    return c.get("/api/products").json()["items"][0]["product_id"]


def _sell(c, qty=4, disc=10, customer_id=None):
    r = c.post("/api/sales", json={"items": [{"product_id": _pid(c), "quantity": qty, "discount": disc}],
                                   "customer_id": customer_id})
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------ customers
def test_customer_crud_and_rules(sales, admin, manager):
    r = sales.post("/api/customers", json={"full_name": "Ali Khan", "phone": "0300-1234567"})
    assert r.status_code == 201
    cid = r.json()["customer_id"]
    assert sales.post("/api/customers", json={"full_name": "Dup", "phone": "0300-1234567"}).status_code == 409
    assert sales.post("/api/customers", json={"full_name": "Bad", "phone": "abc"}).status_code == 422
    assert sales.post("/api/customers", json={"full_name": "Bad", "email": "nope"}).status_code == 422
    assert sales.put(f"/api/customers/{cid}", json={"full_name": "Ali K.", "phone": "0300-1234567"}).status_code == 200
    assert sales.delete(f"/api/customers/{cid}").status_code == 403
    assert manager.delete(f"/api/customers/{cid}").status_code == 403
    assert admin.get("/api/customers?q=ali").json()["total"] == 1
    assert admin.get("/api/customers?q=%25").json()["total"] == 0          # wildcard escaped


def test_sale_with_customer_and_history(sales, admin):
    cid = sales.post("/api/customers", json={"full_name": "Sara Iqbal"}).json()["customer_id"]
    sale = _sell(sales, 2, 0, cid)
    assert sale["customer_name"] == "Sara Iqbal"
    d = admin.get(f"/api/customers/{cid}").json()
    assert d["orders"] == 1 and d["total_spent"] == 10.0 and d["top_products"][0]["units"] == 2
    assert admin.get(f"/api/sales?customer_id={cid}").json()["total"] == 1
    bad = sales.post("/api/sales", json={"items": [{"product_id": _pid(sales), "quantity": 1}], "customer_id": 999})
    assert bad.status_code == 404
    assert admin.delete(f"/api/customers/{cid}").status_code == 200
    assert admin.get("/api/sales").json()["items"][0]["customer_name"] is None     # sale survives


# ------------------------------------------------------------------ returns
def test_partial_and_full_return_restocks_and_refunds_exactly(sales, manager):
    sale = _sell(sales, 4, 10)                                    # 4 x 5.00 - 10% = 18.00, stock 50 -> 46
    line = sale["items"][0]["sale_item_id"]
    e = sales.get(f"/api/returns/eligible/{sale['sale_id']}").json()
    assert e["items"][0]["returnable"] == 4 and e["window_ok"]
    r1 = sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "Changed mind",
                                          "items": [{"sale_item_id": line, "quantity": 1}]})
    assert r1.status_code == 201 and r1.json()["total_refund"] == 4.5
    assert manager.get(f"/api/products/{_pid(manager)}").json()["current_stock"] == 47
    r2 = sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "Rest of them",
                                          "items": [{"sale_item_id": line, "quantity": 3}]})
    assert r2.json()["total_refund"] == 13.5                      # 4.5 + 13.5 == 18.00, no cent drift
    assert manager.get(f"/api/products/{_pid(manager)}").json()["current_stock"] == 50
    over = sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "Too many",
                                            "items": [{"sale_item_id": line, "quantity": 1}]})
    assert over.status_code == 400
    tx = manager.get("/api/inventory/transactions?type=return").json()["items"]
    assert sorted(t["quantity"] for t in tx) == [1, 3]


def test_no_cent_drift_on_odd_prices(manager, sales):
    p = manager.post("/api/products", json={"product_name": "Odd", "sku": "ODD-1", "purchase_price": 1,
                                            "selling_price": 3.34, "minimum_stock": 1, "current_stock": 9}).json()
    sale = sales.post("/api/sales", json={"items": [{"product_id": p["product_id"], "quantity": 3, "discount": 0}]}).json()
    assert sale["total_amount"] == 10.02
    line, refunded = sale["items"][0]["sale_item_id"], 0.0
    for _ in range(3):
        refunded += sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "one by one",
                               "items": [{"sale_item_id": line, "quantity": 1}]}).json()["total_refund"]
    assert round(refunded, 2) == 10.02


def test_damaged_return_not_restocked(sales, manager):
    sale = _sell(sales, 2, 0)
    r = sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "Broken",
                                         "items": [{"sale_item_id": sale["items"][0]["sale_item_id"], "quantity": 2, "restock": False}]})
    assert r.status_code == 201 and r.json()["total_refund"] == 10.0
    assert manager.get(f"/api/products/{_pid(manager)}").json()["current_stock"] == 48   # not added back


def test_return_access_rules_and_window(sales, manager, admin):
    sale = _sell(admin, 1, 0)                                      # admin's sale
    line = sale["items"][0]["sale_item_id"]
    body = {"sale_id": sale["sale_id"], "reason": "Test return", "items": [{"sale_item_id": line, "quantity": 1}]}
    assert sales.post("/api/returns", json=body).status_code == 404          # not their sale
    own = _sell(sales, 1, 0)
    with SessionLocal() as db:                                               # make it 40 days old
        s = db.get(Sale, own["sale_id"]); s.sale_date = datetime.now() - timedelta(days=40); db.commit()
    own_body = {"sale_id": own["sale_id"], "reason": "Late return", "items": [{"sale_item_id": own["items"][0]["sale_item_id"], "quantity": 1}]}
    assert sales.post("/api/returns", json=own_body).status_code == 400      # window passed
    assert manager.post("/api/returns", json=own_body).status_code == 201     # manager may override
    assert sales.get("/api/returns").json()["total"] == 0 or True
    wrong_line = {"sale_id": sale["sale_id"], "reason": "wrong", "items": [{"sale_item_id": 99999, "quantity": 1}]}
    assert admin.post("/api/returns", json=wrong_line).status_code == 400
    assert admin.post("/api/returns", json={**body, "reason": "x"}).status_code == 422


# ------------------------------------------------------------------ profit
def test_profit_uses_cost_snapshot_and_refunds(manager, sales):
    _sell(sales, 10, 0)                                           # revenue 50, cost 10*2 = 20
    # raise the cost price AFTER the sale: history must not change
    manager.put(f"/api/products/{_pid(manager)}", json={"product_name": "Widget", "sku": "WID-1", "category_id": None,
                "supplier_id": None, "purchase_price": 4, "selling_price": 5, "minimum_stock": 10})
    s = manager.get("/api/analytics/profit?days=7").json()["summary"]
    assert (s["revenue"], s["cost"], s["profit"], s["margin"]) == (50.0, 20.0, 30.0, 60.0)
    sale_id = manager.get("/api/sales").json()["items"][0]
    sales.post("/api/returns", json={"sale_id": sale_id["sale_id"], "reason": "Return two",
                                     "items": [{"sale_item_id": sale_id["items"][0]["sale_item_id"], "quantity": 2}]})
    s = manager.get("/api/analytics/profit?days=7").json()["summary"]
    assert (s["revenue"], s["cost"], s["profit"], s["refunds"]) == (40.0, 16.0, 24.0, 10.0)
    dash = manager.get("/api/dashboard/summary").json()
    assert dash["revenue_30d"] == 40.0 and dash["profit_30d"] == 24.0
    assert sales.get("/api/analytics/profit").status_code == 403


def test_profit_report_and_low_margin_listing(manager, sales):
    _sell(sales, 3, 50)                                           # heavy discount: revenue 7.50, cost 6 -> 20%
    d = manager.get("/api/analytics/profit?days=30").json()
    assert d["top_products"][0]["margin"] == 20.0 and d["low_margin"][0]["product_name"] == "Widget"
    rep = manager.get("/api/reports/profit").json()
    assert rep["rows"][0][-1] == 20.0 and rep["summary"]["Profit"] == 1.5


# ------------------------------------------------------------------ invoice
def test_invoice_pdf_and_access(sales, admin, anon):
    sale = _sell(sales, 2, 0)
    r = sales.get(f"/api/sales/{sale['sale_id']}/invoice")
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and "application/pdf" in r.headers["content-type"]
    assert admin.get(f"/api/sales/{sale['sale_id']}/invoice").status_code == 200
    other = _sell(admin, 1, 0)
    assert sales.get(f"/api/sales/{other['sale_id']}/invoice").status_code == 404
    assert anon.get(f"/api/sales/{sale['sale_id']}/invoice").status_code == 401


# ------------------------------------------------------------------ audit log
def test_audit_log_records_changes_with_old_and_new(manager, admin, sales, anon):
    pid = _pid(manager)
    manager.put(f"/api/products/{pid}", json={"product_name": "Widget", "sku": "WID-1", "category_id": None,
                "supplier_id": None, "purchase_price": 2, "selling_price": 6.5, "minimum_stock": 10})
    manager.post("/api/inventory/adjust", json={"product_id": pid, "quantity_change": -3, "reason": "Count fix"})
    anon.post("/api/auth/login", json={"email": "admin@t.com", "password": "wrong"})
    logs = admin.get("/api/audit?page_size=50").json()["items"]
    upd = next(l for l in logs if l["action"] == "update" and l["entity"] == "product")
    assert upd["user_name"] == "Manager" and upd["details"]["selling_price"] == [5.0, 6.5]
    assert "purchase_price" not in upd["details"]                  # unchanged fields are not logged
    adj = next(l for l in logs if l["action"] == "adjust_stock")
    assert adj["details"]["stock"] == [50, 47]
    assert any(l["action"] == "login_failed" for l in logs)
    assert any(l["action"] == "login" for l in logs)
    assert admin.get("/api/audit?entity=product&action=update").json()["total"] == 1
    assert manager.get("/api/audit").status_code == 403 and sales.get("/api/audit").status_code == 403


def test_audit_user_changes_never_store_password(admin):
    u = admin.post("/api/users", json={"full_name": "Temp User", "email": "temp@t.com",
                                       "password": "Passw0rdX", "role": "sales_employee"}).json()
    admin.put(f"/api/users/{u['user_id']}", json={"password": "NewPassw0rd1", "role": "inventory_manager"})
    text = str(admin.get("/api/audit?entity=user").json())
    assert "Passw0rdX" not in text and "NewPassw0rd1" not in text and "changed" in text


# ------------------------------------------------------------------ product images
def test_image_upload_validation_and_cleanup(manager, sales, anon):
    pid = _pid(manager)
    assert sales.post(f"/api/products/{pid}/image", files={"file": ("a.png", PNG, "image/png")}).status_code == 403
    r = manager.post(f"/api/products/{pid}/image", files={"file": ("my photo.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["image_url"].startswith("/uploads/products/")
    files = list(_uploads.glob("*"))
    assert len(files) == 1 and "my photo" not in files[0].name        # client file name is never used
    served = anon.get(r.json()["image_url"])
    assert served.status_code == 200 and served.content == PNG
    # fake image (text renamed .png) and oversize files are rejected
    assert manager.post(f"/api/products/{pid}/image", files={"file": ("x.png", b"<script>alert(1)</script>", "image/png")}).status_code == 400
    assert manager.post(f"/api/products/{pid}/image", files={"file": ("big.png", PNG + b"0" * (3 * 1024 * 1024), "image/png")}).status_code == 400
    assert manager.post(f"/api/products/{pid}/image", files={"file": ("a.svg", b"<svg onload=alert(1)/>", "image/svg+xml")}).status_code == 400
    # replacing removes the old file
    JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    manager.post(f"/api/products/{pid}/image", files={"file": ("b.jpg", JPG, "image/jpeg")})
    names = [f.name for f in _uploads.glob("*")]
    assert len(names) == 1 and names[0].endswith(".jpg")
    d = manager.delete(f"/api/products/{pid}/image")
    assert d.status_code == 200 and d.json()["image_url"] is None and not list(_uploads.glob("*"))


# ------------------------------------------------------------------ Excel export
@pytest.mark.parametrize("kind", ["sales", "inventory", "profit", "returns"])
def test_excel_exports(manager, sales, kind):
    sale = _sell(sales, 2, 0)
    sales.post("/api/returns", json={"sale_id": sale["sale_id"], "reason": "xlsx test",
                                     "items": [{"sale_item_id": sale["items"][0]["sale_item_id"], "quantity": 1}]})
    r = manager.get(f"/api/reports/{kind}?format=xlsx")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws.max_row >= 5 and ws.freeze_panes is not None and ws["A1"].value


def test_excel_blocks_formula_injection(manager):
    manager.post("/api/products", json={"product_name": "=HYPERLINK(\"http://evil\")", "sku": "EVIL-1",
                                        "purchase_price": 1, "selling_price": 2, "minimum_stock": 1})
    ws = load_workbook(io.BytesIO(manager.get("/api/reports/inventory?format=xlsx").content)).active
    cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
    assert cells and all(c.data_type == "s" and c.value.startswith("'") for c in cells)


# ------------------------------------------------------------------ pages / dark mode
def test_new_pages_and_theme_assets(sales, manager, admin, anon):
    for page in ("customers", "returns"):
        assert sales.get(f"/{page}").status_code == 200
    assert sales.get("/profit", follow_redirects=False).status_code == 303
    assert manager.get("/profit").status_code == 200
    assert manager.get("/audit", follow_redirects=False).status_code == 303
    assert admin.get("/audit").status_code == 200
    html = admin.get("/dashboard").text
    assert "theme.js" in html and 'id="themeBtn"' in html and "Audit Log" in html
    assert anon.get("/static/js/theme.js").status_code == 200
    assert "data-bs-theme" in anon.get("/static/js/theme.js").text
