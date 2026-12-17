"""Report generation: JSON preview, CSV and PDF exports."""
import csv
import io
from datetime import date, datetime, time

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.catalog import Product
from app.models.returns import SaleReturn, SaleReturnItem
from app.models.transactions import Sale, SaleItem
from app.services import analytics_service, forecast_service

PDF_ROW_LIMIT = 400


def _sales_report(db: Session, start: date | None, end: date | None) -> dict:
    conds = []
    if start:
        conds.append(Sale.sale_date >= datetime.combine(start, time.min))
    if end:
        conds.append(Sale.sale_date <= datetime.combine(end, time.max))
    rows = db.execute(
        select(Sale.sale_id, Sale.sale_date, SaleItem, Product.product_name, Product.sku)
        .join(SaleItem, SaleItem.sale_id == Sale.sale_id)
        .join(Product, Product.product_id == SaleItem.product_id)
        .where(*conds).order_by(Sale.sale_id.desc()).limit(20000)).all()
    sales = {s.sale_id: s for s in db.scalars(
        select(Sale).options(joinedload(Sale.user)).where(
            Sale.sale_id.in_({r[0] for r in rows}) if rows else Sale.sale_id == -1))}
    data, total, units = [], 0.0, 0
    for sale_id, sale_date, item, pname, sku in rows:
        data.append([sale_id, sale_date.strftime("%Y-%m-%d %H:%M"), sales[sale_id].employee_name,
                     pname, sku, item.quantity, float(item.unit_price), float(item.discount),
                     float(item.subtotal)])
        total += float(item.subtotal)
        units += item.quantity
    return {"title": "Sales Report",
            "columns": ["Sale #", "Date", "Employee", "Product", "SKU", "Qty", "Unit Price",
                        "Discount %", "Subtotal"],
            "rows": data,
            "summary": {"Line items": len(data), "Units sold": units, "Revenue": round(total, 2)}}


def _inventory_report(db: Session) -> dict:
    products = db.scalars(select(Product).options(joinedload(Product.category),
                                                  joinedload(Product.supplier))
                          .where(Product.is_active.is_(True)).order_by(Product.product_name)).all()
    rows, value = [], 0.0
    for p in products:
        v = p.current_stock * float(p.purchase_price)
        value += v
        rows.append([p.sku, p.product_name, p.category_name or "-", p.supplier_name or "-",
                     p.current_stock, p.minimum_stock, float(p.purchase_price), round(v, 2),
                     p.stock_status.replace("_", " ")])
    return {"title": "Inventory Report",
            "columns": ["SKU", "Product", "Category", "Supplier", "Stock", "Min Stock",
                        "Unit Cost", "Stock Value", "Status"],
            "rows": rows,
            "summary": {"Products": len(rows), "Total inventory value": round(value, 2)}}


def _forecast_report(db: Session) -> dict:
    recs = forecast_service.recommendations(db, 30)
    summ = {s["product_id"]: s for s in forecast_service.forecast_summary(db)}
    rows, cost = [], 0.0
    for r in recs:
        s = summ.get(r["product_id"], {})
        cost += r["estimated_cost"]
        rows.append([r["sku"], r["product_name"], r["current_stock"], s.get("next_7", 0),
                     s.get("next_30", 0), s.get("next_90", 0), r["reorder_point"],
                     r["suggested_order_qty"], r["estimated_cost"], r["status"].replace("_", " ")])
    return {"title": "Demand Forecast & Reorder Report",
            "columns": ["SKU", "Product", "Stock", "Next 7d", "Next 30d", "Next 90d",
                        "Reorder Pt", "Order Qty", "Est. Cost", "Status"],
            "rows": rows,
            "summary": {"Products": len(rows),
                        "To reorder": sum(1 for r in recs if r["suggested_order_qty"] > 0),
                        "Estimated purchase cost": round(cost, 2)}}


def _profit_report(db: Session, start: date | None, end: date | None) -> dict:
    rows = sorted(analytics_service.product_profit_rows(db, start, end), key=lambda r: -r["profit"])
    data = [[r["sku"], r["product_name"], r["category"], r["units"], r["revenue"], r["cost"],
             r["profit"], r["margin"]] for r in rows]
    rev, cost = sum(r["revenue"] for r in rows), sum(r["cost"] for r in rows)
    return {"title": "Profit & Margin Report",
            "columns": ["SKU", "Product", "Category", "Net units", "Net revenue", "Cost",
                        "Profit", "Margin %"],
            "rows": data,
            "summary": {"Products sold": len(rows), "Net revenue": round(rev, 2),
                        "Cost": round(cost, 2), "Profit": round(rev - cost, 2),
                        "Margin %": round((rev - cost) / rev * 100, 1) if rev > 0 else 0}}


def _returns_report(db: Session, start: date | None, end: date | None) -> dict:
    from sqlalchemy import select
    conds = []
    if start:
        conds.append(SaleReturn.return_date >= datetime.combine(start, time.min))
    if end:
        conds.append(SaleReturn.return_date <= datetime.combine(end, time.max))
    returns = db.scalars(select(SaleReturn).options(
        selectinload(SaleReturn.items).joinedload(SaleReturnItem.product),
        joinedload(SaleReturn.user), joinedload(SaleReturn.sale).joinedload(Sale.customer))
        .where(*conds).order_by(SaleReturn.return_id.desc()).limit(5000)).unique().all()
    data, refund = [], 0.0
    for r in returns:
        for it in r.items:
            data.append([r.return_id, r.return_date.strftime("%Y-%m-%d %H:%M"), r.sale_id,
                         r.customer_name or "Walk-in", it.product_name, it.sku, it.quantity,
                         float(it.refund_amount), "Yes" if it.restocked else "No (damaged)",
                         r.reason, r.employee_name])
            refund += float(it.refund_amount)
    return {"title": "Returns & Refunds Report",
            "columns": ["Return #", "Date", "Sale #", "Customer", "Product", "SKU", "Qty",
                        "Refund", "Restocked", "Reason", "Processed by"],
            "rows": data,
            "summary": {"Returns": len(returns), "Line items": len(data),
                        "Total refunded": round(refund, 2)}}


def build_report(db: Session, kind: str, start: date | None, end: date | None) -> dict:
    if kind == "sales":
        return _sales_report(db, start, end)
    if kind == "inventory":
        return _inventory_report(db)
    if kind == "profit":
        return _profit_report(db, start, end)
    if kind == "returns":
        return _returns_report(db, start, end)
    return _forecast_report(db)


def _safe_cell(v):
    """Prevent CSV/Excel formula injection."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def to_csv(report: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(report["columns"])
    for row in report["rows"]:
        w.writerow([_safe_cell(c) for c in row])
    return buf.getvalue().encode("utf-8-sig")


def to_xlsx(report: dict) -> bytes:
    """Excel export with styled header, frozen header row, filters and number formats."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([report["title"]])
    ws["A1"].font = Font(size=16, bold=True, color="4F46E5")
    ws.append([f"Generated {datetime.now():%Y-%m-%d %H:%M}"])
    for k, v in report["summary"].items():
        ws.append([k, v])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    ws.append([])
    header_row = ws.max_row + 1
    ws.append(report["columns"])
    for c in range(1, len(report["columns"]) + 1):
        cell = ws.cell(header_row, c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in report["rows"]:
        ws.append([_safe_cell(v) for v in row])
        for c, v in enumerate(row, 1):
            cell = ws.cell(ws.max_row, c)
            if isinstance(v, str):
                cell.data_type = "s"                       # never treat text as a formula
            elif isinstance(v, float):
                cell.number_format = "#,##0.00"
    ws.freeze_panes = ws.cell(header_row + 1, 1)
    if report["rows"]:
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(report['columns']))}{ws.max_row}"
    for c, name in enumerate(report["columns"], 1):
        longest = max([len(str(name))] + [len(str(r[c - 1])) for r in report["rows"][:200]])
        ws.column_dimensions[get_column_letter(c)].width = min(max(longest + 3, 10), 45)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(report: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                            topMargin=28, bottomMargin=28, title=report["title"])
    styles = getSampleStyleSheet()
    story = [Paragraph(report["title"], styles["Title"]),
             Paragraph(f"Generated {datetime.now():%Y-%m-%d %H:%M}", styles["Normal"]),
             Spacer(1, 8)]
    story.append(Paragraph(" &nbsp;|&nbsp; ".join(f"<b>{k}</b>: {v:,}" if isinstance(v, (int, float))
                                                   else f"<b>{k}</b>: {v}"
                                                   for k, v in report["summary"].items()),
                           styles["Normal"]))
    story.append(Spacer(1, 10))
    rows = report["rows"][:PDF_ROW_LIMIT]
    cell = styles["BodyText"]
    cell.fontSize = 7
    cell.leading = 8
    table_data = [report["columns"]] + [
        [Paragraph(str(c).replace("&", "&amp;").replace("<", "&lt;"), cell) for c in row]
        for row in rows]
    t = Table(table_data, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(t)
    if len(report["rows"]) > PDF_ROW_LIMIT:
        story += [Spacer(1, 8), Paragraph(
            f"Showing first {PDF_ROW_LIMIT} of {len(report['rows'])} rows. Download the CSV for all rows.",
            styles["Italic"])]
    doc.build(story)
    return buf.getvalue()
