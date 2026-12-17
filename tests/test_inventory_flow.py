"""Products, sales, purchases and stock integrity."""


def _product_id(client):
    return client.get("/api/products").json()["items"][0]["product_id"]


def test_product_crud_and_validation(manager, admin, sales):
    body = {"product_name": "Gadget", "sku": "gad-9", "purchase_price": 3, "selling_price": 6,
            "minimum_stock": 5, "current_stock": 20}
    r = manager.post("/api/products", json=body)
    assert r.status_code == 201 and r.json()["sku"] == "GAD-9" and r.json()["current_stock"] == 20
    pid = r.json()["product_id"]
    assert manager.post("/api/products", json=body).status_code == 409          # duplicate SKU
    assert manager.post("/api/products", json={**body, "sku": "bad sku!"}).status_code == 422
    assert manager.post("/api/products", json={**body, "sku": "NEG-1", "selling_price": -1}).status_code == 422
    assert sales.post("/api/products", json=body).status_code == 403
    assert manager.delete(f"/api/products/{pid}").status_code == 403           # admin only
    assert admin.delete(f"/api/products/{pid}").status_code == 200
    assert admin.get(f"/api/products/{pid}").status_code == 404


def test_sale_reduces_stock_and_logs_transaction(sales, manager):
    pid = _product_id(sales)
    r = sales.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 4, "discount": 10}]})
    assert r.status_code == 201
    sale = r.json()
    assert sale["total_amount"] == 18.0          # 4 * 5.00 * 0.9
    assert sale["items"][0]["unit_price"] == 5.0
    assert manager.get(f"/api/products/{pid}").json()["current_stock"] == 46
    tx = manager.get("/api/inventory/transactions?type=sale").json()["items"]
    assert tx[0]["quantity"] == -4


def test_cannot_oversell(sales, manager):
    pid = _product_id(sales)
    r = sales.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 999}]})
    assert r.status_code == 409
    assert manager.get(f"/api/products/{pid}").json()["current_stock"] == 50      # unchanged
    assert manager.get("/api/sales").json()["total"] == 0                        # rolled back


def test_sale_validation(sales):
    pid = _product_id(sales)
    assert sales.post("/api/sales", json={"items": []}).status_code == 422
    assert sales.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 0}]}).status_code == 422
    assert sales.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 1, "discount": 150}]}).status_code == 422
    dup = {"items": [{"product_id": pid, "quantity": 1}, {"product_id": pid, "quantity": 2}]}
    assert sales.post("/api/sales", json=dup).status_code == 422
    assert sales.post("/api/sales", json={"items": [{"product_id": 9999, "quantity": 1}]}).status_code == 404


def test_sales_employee_sees_only_own_sales(sales, admin):
    pid = _product_id(sales)
    sales.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 1}]})
    admin.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 1}]})
    assert sales.get("/api/sales").json()["total"] == 1
    assert admin.get("/api/sales").json()["total"] == 2
    admin_sale = admin.get("/api/sales").json()["items"][0]["sale_id"]
    assert sales.get(f"/api/sales/{admin_sale}").status_code == 404


def test_purchase_receive_flow(manager):
    pid = _product_id(manager)
    sup = manager.get("/api/suppliers").json()[0]["supplier_id"]
    r = manager.post("/api/purchases", json={"supplier_id": sup, "items": [
        {"product_id": pid, "quantity": 30, "unit_cost": 2.5}]})
    assert r.status_code == 201 and r.json()["status"] == "pending"
    assert manager.get(f"/api/products/{pid}").json()["current_stock"] == 50     # not yet received
    po = r.json()["purchase_id"]
    assert manager.post(f"/api/purchases/{po}/receive").json()["status"] == "received"
    p = manager.get(f"/api/products/{pid}").json()
    assert p["current_stock"] == 80 and p["purchase_price"] == 2.5
    assert manager.post(f"/api/purchases/{po}/receive").status_code == 409        # no double receive
    assert manager.post(f"/api/purchases/{po}/cancel").status_code == 409


def test_cancel_pending_purchase(manager):
    pid = _product_id(manager)
    sup = manager.get("/api/suppliers").json()[0]["supplier_id"]
    po = manager.post("/api/purchases", json={"supplier_id": sup, "items": [
        {"product_id": pid, "quantity": 5, "unit_cost": 1}]}).json()["purchase_id"]
    assert manager.post(f"/api/purchases/{po}/cancel").json()["status"] == "cancelled"
    assert manager.get(f"/api/products/{pid}").json()["current_stock"] == 50


def test_stock_adjustment_and_alerts(manager):
    pid = _product_id(manager)
    assert manager.post("/api/inventory/adjust", json={"product_id": pid, "quantity_change": -45,
                                                       "reason": "Damaged goods"}).status_code == 200
    alerts = manager.get("/api/inventory/alerts").json()
    assert [p["product_id"] for p in alerts["low_stock"]] == [pid]
    assert manager.post("/api/inventory/adjust", json={"product_id": pid, "quantity_change": -100,
                                                       "reason": "too much"}).status_code == 409
    assert manager.post("/api/inventory/adjust", json={"product_id": pid, "quantity_change": 0,
                                                       "reason": "nothing"}).status_code == 422


def test_category_and_supplier_rules(manager, admin):
    cats = manager.get("/api/categories").json()
    assert cats[0]["product_count"] == 1
    assert admin.delete(f"/api/categories/{cats[0]['category_id']}").status_code == 409   # in use
    assert manager.post("/api/categories", json={"category_name": "test cat"}).status_code == 409
    bad = manager.post("/api/suppliers", json={"supplier_name": "S", "email": "bad"})
    assert bad.status_code == 422
    ok = manager.post("/api/suppliers", json={"supplier_name": "Good Co", "phone": "+92 21 555", "lead_time_days": 4})
    assert ok.status_code == 201


def test_product_search_and_filters(manager):
    r = manager.get("/api/products?q=widg").json()
    assert r["total"] == 1
    assert manager.get("/api/products?q=%25").json()["total"] == 0          # wildcard is escaped
    assert manager.get("/api/products?status=out_of_stock").json()["total"] == 0
    assert manager.get("/api/products?status=bogus").status_code == 422


def test_dashboard_by_role(sales, manager):
    s = sales.get("/api/dashboard/summary").json()
    assert s["inventory_value"] is None and s["forecast_chart"] is None
    m = manager.get("/api/dashboard/summary").json()
    assert m["inventory_value"] == 100.0 and m["total_products"] == 1
