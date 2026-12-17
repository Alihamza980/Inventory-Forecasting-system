"""Populate the database with demo users, catalog and ~18 months of realistic sales history.

Usage:
    python -m scripts.seed_data            # seed an empty database
    python -m scripts.seed_data --reset    # wipe ALL data first, then seed
    python -m scripts.seed_data --days 365 # history length (default 540)

Demo logins (change them after the first login!):
    admin@smartinv.com    / Admin@123     (admin)
    manager@smartinv.com  / Manager@123   (inventory manager)
    sales@smartinv.com    / Sales@123     (sales employee)
"""
import argparse
import csv
import math
from datetime import date, datetime, timedelta
from decimal import Decimal

import numpy as np
from sqlalchemy import delete, insert, select

from app.core.config import settings
from app.core.security import hash_password
from app.db.database import Base, SessionLocal, engine
from app.models import (AuditLog, Category, Customer, Forecast, InventoryTransaction, MLModelRun,
                        Product, Purchase, PurchaseItem, Sale, SaleItem, SaleReturn,
                        SaleReturnItem, Supplier, User)
from app.schemas.returns import ReturnCreate, ReturnItemIn
from app.services import audit_service, return_service

SEED = 42

CATEGORIES = {
    "Beverages": "Soft drinks, juices, water, tea and coffee",
    "Snacks": "Chips, biscuits, chocolates and nuts",
    "Dairy & Eggs": "Milk, yogurt, cheese, butter and eggs",
    "Household": "Cleaning supplies and home essentials",
    "Personal Care": "Soap, shampoo, toothpaste and hygiene",
    "Stationery": "Notebooks, pens and office supplies",
}

# name, phone, email, lead time (days)
SUPPLIERS = [
    ("FreshSip Distributors", "+92 21 1110001", "orders@freshsip.example", 3),
    ("CrunchTime Foods", "+92 21 1110002", "sales@crunchtime.example", 5),
    ("DairyBest Ltd", "+92 21 1110003", "supply@dairybest.example", 2),
    ("HomeCare Wholesale", "+92 21 1110004", "b2b@homecare.example", 8),
    ("PaperTrail Traders", "+92 21 1110005", "info@papertrail.example", 12),
]

# sku, name, category, supplier idx, cost, price, base daily demand, weekend factor,
# seasonal amplitude, seasonal peak day-of-year, yearly trend
PRODUCTS = [
    ("BEV-001", "Mineral Water 1.5L", "Beverages", 0, 0.35, 0.60, 38, 1.10, 0.35, 200, 0.10),
    ("BEV-002", "Cola 500ml", "Beverages", 0, 0.55, 0.95, 30, 1.25, 0.40, 190, 0.05),
    ("BEV-003", "Orange Juice 1L", "Beverages", 0, 1.10, 1.90, 14, 1.15, 0.30, 185, 0.00),
    ("BEV-004", "Green Tea Box (25)", "Beverages", 0, 1.40, 2.60, 9, 0.95, -0.30, 15, 0.08),
    ("BEV-005", "Instant Coffee 200g", "Beverages", 0, 3.20, 5.40, 7, 0.90, -0.25, 15, 0.12),
    ("SNK-001", "Potato Chips 150g", "Snacks", 1, 0.60, 1.20, 26, 1.35, 0.10, 120, 0.04),
    ("SNK-002", "Chocolate Bar 50g", "Snacks", 1, 0.45, 0.90, 22, 1.30, 0.20, 350, 0.06),
    ("SNK-003", "Salted Peanuts 200g", "Snacks", 1, 0.90, 1.70, 11, 1.20, 0.00, 1, 0.00),
    ("SNK-004", "Butter Biscuits Pack", "Snacks", 1, 0.70, 1.30, 18, 1.15, -0.10, 20, 0.03),
    ("SNK-005", "Trail Mix 300g", "Snacks", 1, 2.10, 3.90, 3, 1.10, 0.00, 1, 0.00),
    ("DAI-001", "Fresh Milk 1L", "Dairy & Eggs", 2, 0.80, 1.35, 42, 0.90, 0.05, 200, 0.02),
    ("DAI-002", "Yogurt 500g", "Dairy & Eggs", 2, 0.65, 1.15, 20, 1.00, 0.25, 195, 0.04),
    ("DAI-003", "Cheddar Cheese 200g", "Dairy & Eggs", 2, 1.90, 3.30, 8, 1.10, 0.00, 1, 0.05),
    ("DAI-004", "Eggs Tray (30)", "Dairy & Eggs", 2, 3.40, 5.20, 12, 1.05, -0.15, 15, 0.00),
    ("DAI-005", "Salted Butter 250g", "Dairy & Eggs", 2, 1.60, 2.70, 9, 1.00, -0.10, 20, 0.02),
    ("HOU-001", "Dish Soap 750ml", "Household", 3, 0.95, 1.80, 13, 1.00, 0.00, 1, 0.03),
    ("HOU-002", "Laundry Detergent 2kg", "Household", 3, 4.20, 7.50, 8, 1.05, 0.00, 1, 0.04),
    ("HOU-003", "Floor Cleaner 1L", "Household", 3, 1.30, 2.40, 6, 1.00, 0.00, 1, 0.00),
    ("HOU-004", "Trash Bags (30)", "Household", 3, 1.20, 2.20, 7, 1.00, 0.00, 1, 0.02),
    ("HOU-005", "Air Freshener Spray", "Household", 3, 1.50, 2.80, 2, 1.10, 0.00, 1, 0.00),
    ("PER-001", "Hand Soap Bar (3 pack)", "Personal Care", 3, 1.10, 2.00, 16, 1.00, 0.10, 190, 0.03),
    ("PER-002", "Shampoo 400ml", "Personal Care", 3, 2.60, 4.80, 9, 1.05, 0.00, 1, 0.05),
    ("PER-003", "Toothpaste 150g", "Personal Care", 3, 1.00, 1.90, 15, 1.00, 0.00, 1, 0.02),
    ("PER-004", "Sunscreen SPF50", "Personal Care", 3, 4.80, 8.90, 4, 1.20, 0.80, 185, 0.10),
    ("PER-005", "Hand Sanitizer 250ml", "Personal Care", 3, 1.30, 2.50, 3, 1.00, -0.20, 15, -0.10),
    ("STA-001", "A4 Notebook 200pg", "Stationery", 4, 1.10, 2.10, 10, 0.85, 0.45, 245, 0.05),
    ("STA-002", "Ballpoint Pens (10)", "Stationery", 4, 0.80, 1.60, 14, 0.85, 0.40, 245, 0.03),
    ("STA-003", "Highlighters (4)", "Stationery", 4, 1.20, 2.30, 5, 0.85, 0.35, 245, 0.00),
    ("STA-004", "Printer Paper A4 (500)", "Stationery", 4, 3.60, 6.20, 6, 0.80, 0.10, 245, 0.04),
    ("STA-005", "Desk Organizer", "Stationery", 4, 4.50, 8.50, 1, 0.90, 0.00, 1, 0.00),
]

CUSTOMERS = [
    ("Ahmed Raza", "0300-1234501"), ("Fatima Noor", "0301-1234502"), ("Usman Tariq", "0302-1234503"),
    ("Hina Qureshi", "0303-1234504"), ("Zain Abbas", "0304-1234505"), ("Maryam Siddiqui", "0305-1234506"),
    ("Hassan Ali", "0306-1234507"), ("Ayesha Farooq", "0307-1234508"), ("Imran Sheikh", "0308-1234509"),
    ("Sadia Javed", "0309-1234510"), ("Bilal Hussain", "0310-1234511"), ("Nadia Akram", "0311-1234512"),
    ("Kamran Yousuf", "0312-1234513"), ("Rabia Anwar", "0313-1234514"), ("Faisal Mehmood", "0314-1234515"),
    ("Sara Iqbal", "0315-1234516"), ("Talha Rehman", "0316-1234517"), ("Mehwish Khan", "0317-1234518"),
]
RETURN_REASONS = ["Wrong item purchased", "Customer changed mind", "Packaging damaged", "Quality issue"]

# stock scenarios (by SKU) so every alert type appears in the demo
OUT_OF_STOCK = {"SNK-002", "PER-003"}
LOW_STOCK = {"BEV-002": 0.6, "DAI-001": 0.8, "STA-002": 1.5, "HOU-002": 2.0}   # days of demand left
OVERSTOCK = {"STA-005": 400, "HOU-005": 260, "SNK-005": 150, "PER-005": 120}   # days of demand
PENDING_ORDERS = {"SNK-002": 600, "BEV-002": 700}                               # qty on order


def make_users(db):
    users = [
        User(full_name="System Admin", email="admin@smartinv.com",
             password_hash=hash_password("Admin@123"), role="admin"),
        User(full_name="Ayesha Khan", email="manager@smartinv.com",
             password_hash=hash_password("Manager@123"), role="inventory_manager"),
        User(full_name="Bilal Ahmed", email="sales@smartinv.com",
             password_hash=hash_password("Sales@123"), role="sales_employee"),
        User(full_name="Sana Malik", email="sana@smartinv.com",
             password_hash=hash_password("Sales@123"), role="sales_employee"),
    ]
    db.add_all(users)
    db.flush()
    return users


def simulate_demand(rng, p, d: date, promo: bool) -> int:
    (_, _, _, _, _, _, base, wk, amp, peak, trend) = p
    years = (d - date(2025, 1, 1)).days / 365
    seasonal = 1 + amp * math.cos(2 * math.pi * (d.timetuple().tm_yday - peak) / 365)
    lam = base * (wk if d.weekday() >= 5 else 1.0) * max(seasonal, 0.2) * max(1 + trend * years, 0.3)
    if promo:
        lam *= 1.4
    return int(rng.poisson(lam))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete all existing data first")
    ap.add_argument("--days", type=int, default=540)
    args = ap.parse_args()

    Base.metadata.create_all(engine)
    rng = np.random.default_rng(SEED)

    with SessionLocal() as db:
        if args.reset:
            for model in (AuditLog, SaleReturnItem, SaleReturn, Forecast, MLModelRun,
                          InventoryTransaction, SaleItem, Sale, PurchaseItem, Purchase, Product,
                          Supplier, Category, Customer, User):
                db.execute(delete(model))
            db.commit()
        elif db.scalar(select(User.user_id).limit(1)):
            print("[SKIP] Database already contains data. Use --reset to wipe and re-seed.")
            return

        users = make_users(db)
        seller_ids = [u.user_id for u in users if u.role != "admin"]

        customers = [Customer(full_name=n, phone=ph, address="Karachi") for n, ph in CUSTOMERS]
        db.add_all(customers)
        db.flush()
        customer_ids = [c.customer_id for c in customers]

        cats = {n: Category(category_name=n, description=d) for n, d in CATEGORIES.items()}
        db.add_all(cats.values())
        sups = [Supplier(supplier_name=n, phone=ph, email=em, lead_time_days=lt,
                         address="Karachi, Pakistan") for n, ph, em, lt in SUPPLIERS]
        db.add_all(sups)
        db.flush()

        products = []
        for p in PRODUCTS:
            sku, name, cat, sup_i, cost, price, base = p[:7]
            products.append(Product(
                product_name=name, sku=sku, category_id=cats[cat].category_id,
                supplier_id=sups[sup_i].supplier_id, purchase_price=Decimal(str(cost)),
                selling_price=Decimal(str(price)), current_stock=0,
                minimum_stock=max(5, round(base * 5))))
        db.add_all(products)
        db.flush()

        # ---------------- sales history ----------------
        end = date.today()                      # includes a partial 'today'
        now_dt = datetime.now()
        day_frac = min(1.0, max(0.0, (now_dt.hour * 60 + now_dt.minute - 9 * 60) / (12 * 60)))
        start = end - timedelta(days=args.days - 1)
        promo_days = {pid: set() for pid in range(len(products))}
        for i in range(len(products)):           # 4-6 promo windows of 5-9 days per product
            for _ in range(int(rng.integers(4, 7))):
                s = start + timedelta(days=int(rng.integers(0, args.days - 10)))
                for k in range(int(rng.integers(5, 10))):
                    promo_days[i].add(s + timedelta(days=k))

        sale_rows, item_rows, csv_rows = [], [], []
        sale_id = 1
        for n in range(args.days):
            d = start + timedelta(days=n)
            lines = []
            for i, p in enumerate(PRODUCTS):
                promo = d in promo_days[i]
                qty = simulate_demand(rng, p, d, promo)
                if d == end:
                    qty = int(qty * day_frac)       # only part of today has happened yet
                if qty > 0:
                    disc = float(rng.choice([10, 15, 20, 25])) if promo else 0.0
                    lines.append((i, qty, disc))
                    price = float(products[i].selling_price)
                    if d != end:                 # keep the unfinished day out of the CSV dataset
                        csv_rows.append([d.isoformat(), products[i].product_id, p[0], p[1], p[2],
                                         qty, price, disc])
            rng.shuffle(lines)
            pos = 0
            while pos < len(lines):                     # group lines into baskets of 1-4 items
                chunk = lines[pos:pos + int(rng.integers(1, 5))]
                pos += len(chunk)
                latest = 21 * 60 if d != end else max(9 * 60 + 1, now_dt.hour * 60 + now_dt.minute)
                when = datetime.combine(d, datetime.min.time()) + timedelta(
                    minutes=int(rng.integers(9 * 60, max(latest, 9 * 60 + 1))))
                total = Decimal("0")
                for i, qty, disc in chunk:
                    price = products[i].selling_price
                    sub = (price * qty * Decimal(str(100 - disc)) / 100).quantize(Decimal("0.01"))
                    total += sub
                    item_rows.append({"sale_id": sale_id, "product_id": products[i].product_id,
                                      "quantity": qty, "unit_price": price,
                                      "discount": Decimal(str(disc)), "subtotal": sub,
                                      "unit_cost": products[i].purchase_price})
                cust = int(rng.choice(customer_ids)) if rng.random() < 0.55 else None  # 45% walk-in
                sale_rows.append({"sale_id": sale_id, "user_id": int(rng.choice(seller_ids)),
                                  "customer_id": cust, "sale_date": when, "total_amount": total})
                sale_id += 1

        for k in range(0, len(sale_rows), 2000):
            db.execute(insert(Sale), sale_rows[k:k + 2000])
        for k in range(0, len(item_rows), 2000):
            db.execute(insert(SaleItem), item_rows[k:k + 2000])

        # ---------------- stock scenarios ----------------
        now = datetime.now()
        for p, prod in zip(PRODUCTS, products):
            sku, base = p[0], p[6]
            if sku in OUT_OF_STOCK:
                stock = 0
            elif sku in LOW_STOCK:
                stock = max(1, int(base * LOW_STOCK[sku]))
            elif sku in OVERSTOCK:
                stock = int(base * OVERSTOCK[sku])
            else:
                stock = int(base * rng.uniform(14, 35))
            prod.current_stock = stock
            if stock:
                db.add(InventoryTransaction(product_id=prod.product_id, transaction_type="adjustment",
                                            quantity=stock, notes="Opening stock (seed)",
                                            transaction_date=now - timedelta(days=1)))

        # a few historical received purchases + pending orders
        for sup_i in range(len(sups)):
            sup_products = [pr for pr, pp in zip(products, PRODUCTS) if pp[3] == sup_i][:2]
            pur = Purchase(supplier_id=sups[sup_i].supplier_id, status="received",
                           purchase_date=now - timedelta(days=int(rng.integers(20, 60))),
                           total_amount=Decimal("0"))
            tot = Decimal("0")
            for pr in sup_products:
                q = int(rng.integers(100, 400))
                pur.items.append(PurchaseItem(product_id=pr.product_id, quantity=q,
                                              unit_cost=pr.purchase_price))
                tot += pr.purchase_price * q
            pur.total_amount = tot
            db.add(pur)
        for sku, qty in PENDING_ORDERS.items():
            pr = next(x for x in products if x.sku == sku)
            db.add(Purchase(supplier_id=pr.supplier_id, status="pending",
                            purchase_date=now - timedelta(days=1),
                            total_amount=pr.purchase_price * qty,
                            items=[PurchaseItem(product_id=pr.product_id, quantity=qty,
                                                unit_cost=pr.purchase_price)]))
        db.commit()

        # ---------------- a few demo returns (go through the real service: stock + audit) ----------
        admin = next(u for u in users if u.role == "admin")
        recent = db.scalars(select(Sale).where(Sale.sale_date >= datetime.now() - timedelta(days=12))
                            .order_by(Sale.sale_id.desc()).limit(40)).all()
        done = 0
        for sale in recent:
            if done >= 6:
                break
            item = sale.items[0]
            return_service.create_return(db, admin, ReturnCreate(
                sale_id=sale.sale_id, reason=str(rng.choice(RETURN_REASONS)),
                items=[ReturnItemIn(sale_item_id=item.sale_item_id, quantity=1,
                                    restock=bool(rng.random() > 0.25))]))
            done += 1
        audit_service.record(db, admin, "seed", "system", None,
                             {"note": "Demo data generated", "sales": len(sale_rows), "returns": done})

        # ---------------- CSV dataset (Section 11.1 format) ----------------
        path = settings.BASE_DIR / "data" / "sample_sales.csv"
        path.parent.mkdir(exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Date", "Product_ID", "SKU", "Product_Name", "Category",
                        "Quantity_Sold", "Unit_Price", "Discount"])
            w.writerows(csv_rows)

        print(f"[OK] Seeded {len(users)} users, {len(CATEGORIES)} categories, {len(sups)} suppliers, "
              f"{len(products)} products, {len(sale_rows):,} sales ({len(item_rows):,} line items).")
        print(f"[OK] Sample dataset written to {path}")
        print("Logins: admin@smartinv.com / Admin@123  |  manager@smartinv.com / Manager@123  |  "
              "sales@smartinv.com / Sales@123")


if __name__ == "__main__":
    main()
