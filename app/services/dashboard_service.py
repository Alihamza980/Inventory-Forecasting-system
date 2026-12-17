"""Aggregations for the dashboard (Section 10.2)."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.constants import ROLE_SALES
from app.models.catalog import Category, Product
from app.models.forecast import Forecast
from app.models.returns import SaleReturn
from app.models.transactions import InventoryTransaction, Sale, SaleItem
from app.models.user import User
from app.services import analytics_service


def _f(x) -> float:
    return float(x or 0)


def summary(db: Session, user: User) -> dict:
    is_sales = user.role == ROLE_SALES
    own = [Sale.user_id == user.user_id] if is_sales else []
    today = date.today()
    start30 = datetime.combine(today - timedelta(days=29), time.min)

    # refunds reduce revenue ("net revenue")
    def refunds(since=None) -> float:
        q = select(func.sum(SaleReturn.total_refund))
        if is_sales:
            q = q.join(Sale, Sale.sale_id == SaleReturn.sale_id).where(Sale.user_id == user.user_id)
        if since:
            q = q.where(SaleReturn.return_date >= since)
        return _f(db.scalar(q))

    total_sales = db.scalar(select(func.count()).select_from(Sale).where(*own)) or 0
    revenue = _f(db.scalar(select(func.sum(Sale.total_amount)).where(*own))) - refunds()
    revenue_30 = _f(db.scalar(select(func.sum(Sale.total_amount))
                              .where(Sale.sale_date >= start30, *own))) - refunds(start30)

    active = Product.is_active.is_(True)
    total_products = db.scalar(select(func.count()).select_from(Product).where(active)) or 0
    out_count = db.scalar(select(func.count()).select_from(Product)
                          .where(active, Product.current_stock <= 0)) or 0
    low_count = db.scalar(select(func.count()).select_from(Product)
                          .where(active, Product.current_stock > 0,
                                 Product.current_stock <= Product.minimum_stock)) or 0
    inventory_value = None if is_sales else _f(db.scalar(
        select(func.sum(Product.current_stock * Product.purchase_price)).where(active)))

    # revenue trend (last 30 days, missing days = 0)
    day = func.date(Sale.sale_date)
    trend_rows = {str(d)[:10]: _f(v) for d, v in db.execute(
        select(day, func.sum(Sale.total_amount)).where(Sale.sale_date >= start30, *own)
        .group_by(day)).all()}
    rday = func.date(SaleReturn.return_date)
    rq = select(rday, func.sum(SaleReturn.total_refund)).where(SaleReturn.return_date >= start30)
    if is_sales:
        rq = rq.join(Sale, Sale.sale_id == SaleReturn.sale_id).where(Sale.user_id == user.user_id)
    refund_rows = {str(d)[:10]: _f(v) for d, v in db.execute(rq.group_by(rday)).all()}
    trend = []
    for i in range(30):
        d = (today - timedelta(days=29 - i)).isoformat()
        trend.append({"date": d, "revenue": round(trend_rows.get(d, 0.0) - refund_rows.get(d, 0.0), 2)})

    top = db.execute(
        select(Product.product_name, func.sum(SaleItem.quantity).label("q"))
        .join(SaleItem, SaleItem.product_id == Product.product_id)
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date >= start30, *own)
        .group_by(Product.product_id, Product.product_name)
        .order_by(func.sum(SaleItem.quantity).desc()).limit(6)).all()

    cat_name = func.coalesce(Category.category_name, "Uncategorized")
    by_cat = db.execute(
        select(cat_name, func.sum(SaleItem.subtotal))
        .select_from(SaleItem)
        .join(Product, Product.product_id == SaleItem.product_id)
        .join(Category, Category.category_id == Product.category_id, isouter=True)
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date >= start30, *own).group_by(cat_name)
        .order_by(func.sum(SaleItem.subtotal).desc())).all()

    recent_sales = db.scalars(select(Sale).options(joinedload(Sale.user)).where(*own)
                              .order_by(Sale.sale_id.desc()).limit(6)).all()

    result = {
        "role": user.role,
        "total_products": total_products, "total_sales": total_sales,
        "total_revenue": revenue, "revenue_30d": revenue_30,
        "inventory_value": inventory_value,
        "profit_30d": None,
        "low_stock_count": low_count, "out_of_stock_count": out_count,
        "revenue_trend": trend,
        "top_products": [{"name": n, "units": int(q)} for n, q in top],
        "sales_by_category": [{"category": c, "revenue": _f(v)} for c, v in by_cat],
        "recent_sales": [{"sale_id": s.sale_id, "date": s.sale_date.isoformat(timespec="seconds"),
                          "employee": s.employee_name, "total": _f(s.total_amount)}
                         for s in recent_sales],
        "recent_transactions": [], "forecast_chart": None,
    }
    if is_sales:
        return result

    result["profit_30d"] = analytics_service.profit_overview(db, 30)["summary"]["profit"]
    txs = db.scalars(select(InventoryTransaction).options(joinedload(InventoryTransaction.product))
                     .order_by(InventoryTransaction.transaction_id.desc()).limit(8)).all()
    result["recent_transactions"] = [
        {"product": t.product_name, "type": t.transaction_type, "quantity": t.quantity,
         "date": t.transaction_date.isoformat(timespec="seconds")} for t in txs]

    # demand forecast chart: actual units (last 30 days) + predicted units (next 30 days)
    # history = last 30 COMPLETE days (today is excluded, matching how the model is trained)
    hist_start = datetime.combine(today - timedelta(days=30), time.min)
    today_start = datetime.combine(today, time.min)
    actual = {str(d)[:10]: _f(v) for d, v in db.execute(
        select(day, func.sum(SaleItem.quantity)).join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date >= hist_start, Sale.sale_date < today_start).group_by(day)).all()}
    hist = [{"date": (today - timedelta(days=30 - i)).isoformat(),
             "quantity": actual.get((today - timedelta(days=30 - i)).isoformat(), 0.0)}
            for i in range(30)]
    fc_rows = db.execute(select(Forecast.forecast_date, func.sum(Forecast.predicted_quantity))
                         .group_by(Forecast.forecast_date).order_by(Forecast.forecast_date)
                         .limit(30)).all()
    result["forecast_chart"] = {
        "history": hist,
        "forecast": [{"date": str(d)[:10], "quantity": round(_f(v), 1)} for d, v in fc_rows]}
    return result
