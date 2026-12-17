"""Profit and margin analytics.

Profit uses the cost price recorded at the time of each sale (sale_items.unit_cost), so later
price changes do not rewrite history. Refunds reduce revenue; the cost of items that were
returned to stock is taken back out of cost of goods sold (damaged returns stay a loss).
"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product
from app.models.returns import SaleReturn, SaleReturnItem
from app.models.transactions import Sale, SaleItem


def _f(x) -> float:
    return float(x or 0)


def _bounds(start: date | None, end: date | None):
    s = datetime.combine(start, time.min) if start else None
    e = datetime.combine(end, time.max) if end else None
    return s, e


def product_profit_rows(db: Session, start: date | None, end: date | None) -> list[dict]:
    s, e = _bounds(start, end)
    sale_conds = ([Sale.sale_date >= s] if s else []) + ([Sale.sale_date <= e] if e else [])
    ret_conds = ([SaleReturn.return_date >= s] if s else []) + ([SaleReturn.return_date <= e] if e else [])

    sold = db.execute(
        select(Product.product_id, Product.product_name, Product.sku, Category.category_name,
               func.sum(SaleItem.quantity), func.sum(SaleItem.subtotal),
               func.sum(SaleItem.unit_cost * SaleItem.quantity))
        .select_from(SaleItem)
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .join(Product, Product.product_id == SaleItem.product_id)
        .join(Category, Category.category_id == Product.category_id, isouter=True)
        .where(*sale_conds)
        .group_by(Product.product_id, Product.product_name, Product.sku, Category.category_name)).all()

    ret = {pid: (_f(refund), int(units), _f(cost)) for pid, refund, units, cost in db.execute(
        select(SaleReturnItem.product_id, func.sum(SaleReturnItem.refund_amount),
               func.sum(SaleReturnItem.quantity),
               func.sum(case((SaleReturnItem.restocked.is_(True),
                              SaleReturnItem.quantity * SaleItem.unit_cost), else_=0)))
        .join(SaleReturn, SaleReturn.return_id == SaleReturnItem.return_id)
        .join(SaleItem, SaleItem.sale_item_id == SaleReturnItem.sale_item_id)
        .where(*ret_conds).group_by(SaleReturnItem.product_id)).all()}

    rows = []
    for pid, name, sku, cat, units, revenue, cogs in sold:
        refund, r_units, r_cost = ret.get(pid, (0.0, 0, 0.0))
        net_rev = _f(revenue) - refund
        net_cogs = _f(cogs) - r_cost
        profit = net_rev - net_cogs
        rows.append({"product_id": pid, "product_name": name, "sku": sku,
                     "category": cat or "Uncategorized", "units": int(units) - r_units,
                     "revenue": round(net_rev, 2), "cost": round(net_cogs, 2),
                     "profit": round(profit, 2),
                     "margin": round(profit / net_rev * 100, 1) if net_rev > 0 else 0.0})
    return rows


def profit_overview(db: Session, days: int) -> dict:
    today = date.today()
    start = today - timedelta(days=days - 1)
    s, _ = _bounds(start, None)

    # per-day trend
    day = func.date(Sale.sale_date)
    daily = {str(d)[:10]: [_f(rev), _f(cost)] for d, rev, cost in db.execute(
        select(day, func.sum(SaleItem.subtotal), func.sum(SaleItem.unit_cost * SaleItem.quantity))
        .select_from(SaleItem).join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date >= s).group_by(day)).all()}
    rday = func.date(SaleReturn.return_date)
    for d, refund, cost in db.execute(
            select(rday, func.sum(SaleReturnItem.refund_amount),
                   func.sum(case((SaleReturnItem.restocked.is_(True),
                                  SaleReturnItem.quantity * SaleItem.unit_cost), else_=0)))
            .select_from(SaleReturnItem)
            .join(SaleReturn, SaleReturn.return_id == SaleReturnItem.return_id)
            .join(SaleItem, SaleItem.sale_item_id == SaleReturnItem.sale_item_id)
            .where(SaleReturn.return_date >= s).group_by(rday)).all():
        cell = daily.setdefault(str(d)[:10], [0.0, 0.0])
        cell[0] -= _f(refund)
        cell[1] -= _f(cost)
    trend = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        rev, cost = daily.get(d, [0.0, 0.0])
        trend.append({"date": d, "revenue": round(rev, 2), "profit": round(rev - cost, 2)})

    rows = product_profit_rows(db, start, None)
    revenue = sum(r["revenue"] for r in rows)
    cost = sum(r["cost"] for r in rows)
    profit = revenue - cost
    refunds = _f(db.scalar(select(func.sum(SaleReturn.total_refund)).where(SaleReturn.return_date >= s)))

    cats: dict[str, dict] = {}
    for r in rows:
        c = cats.setdefault(r["category"], {"category": r["category"], "revenue": 0.0, "profit": 0.0})
        c["revenue"] += r["revenue"]
        c["profit"] += r["profit"]
    categories = sorted(({**c, "revenue": round(c["revenue"], 2), "profit": round(c["profit"], 2),
                          "margin": round(c["profit"] / c["revenue"] * 100, 1) if c["revenue"] > 0 else 0.0}
                         for c in cats.values()), key=lambda c: -c["profit"])
    selling = [r for r in rows if r["revenue"] > 0]
    return {
        "days": days,
        "summary": {"revenue": round(revenue, 2), "cost": round(cost, 2), "profit": round(profit, 2),
                    "margin": round(profit / revenue * 100, 1) if revenue > 0 else 0.0,
                    "refunds": round(refunds, 2), "units": sum(r["units"] for r in rows)},
        "trend": trend,
        "categories": categories,
        "top_products": sorted(selling, key=lambda r: -r["profit"])[:10],
        "low_margin": sorted(selling, key=lambda r: r["margin"])[:5],
        "products": sorted(rows, key=lambda r: -r["profit"]),
    }
