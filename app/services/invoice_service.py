"""PDF invoice for a sale."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import settings
from app.models.transactions import Sale


def _esc(text) -> str:
    return str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_invoice_pdf(sale: Sale) -> bytes:
    cur = settings.CURRENCY_SYMBOL
    money = lambda v: f"{cur}{float(v):,.2f}"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Invoice INV-{sale.sale_id:06d}")
    st = getSampleStyleSheet()
    right = ParagraphStyle("r", parent=st["Normal"], alignment=2)
    big = ParagraphStyle("big", parent=st["Title"], textColor=colors.HexColor("#4f46e5"),
                         alignment=0, fontSize=22, spaceAfter=2)
    small = ParagraphStyle("small", parent=st["Normal"], fontSize=9, textColor=colors.HexColor("#6b7280"))

    head = Table([[Paragraph(_esc(settings.SHOP_NAME), big),
                   Paragraph(f"<b>INVOICE</b><br/>INV-{sale.sale_id:06d}", right)],
                  [Paragraph(_esc(settings.SHOP_ADDRESS) + (f"<br/>{_esc(settings.SHOP_PHONE)}" if settings.SHOP_PHONE else ""), small),
                   Paragraph(f"Date: {sale.sale_date:%d %b %Y, %I:%M %p}", right)]],
                 colWidths=[100 * mm, 74 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LINEBELOW", (0, 1), (-1, 1), 1, colors.HexColor("#4f46e5")),
                              ("BOTTOMPADDING", (0, 1), (-1, 1), 8)]))
    story = [head, Spacer(1, 8)]

    story.append(Paragraph(
        f"<b>Billed to:</b> {_esc(sale.customer_name or 'Walk-in customer')}"
        f"&nbsp;&nbsp;&nbsp;&nbsp;<b>Served by:</b> {_esc(sale.employee_name)}", st["Normal"]))
    story.append(Spacer(1, 10))

    data = [["#", "Product", "Qty", "Unit price", "Disc.", "Amount"]]
    for n, it in enumerate(sale.items, 1):
        data.append([str(n), Paragraph(f"{_esc(it.product_name)}<br/><font size=7 color='#6b7280'>{_esc(it.sku)}</font>", st["Normal"]),
                     str(it.quantity), money(it.unit_price), f"{float(it.discount):g}%", money(it.subtotal)])
    t = Table(data, colWidths=[9 * mm, 77 * mm, 15 * mm, 28 * mm, 17 * mm, 28 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [t, Spacer(1, 8)]

    total = Table([[Paragraph("<b>TOTAL</b>", right), Paragraph(f"<b>{money(sale.total_amount)}</b>", right)]],
                  colWidths=[146 * mm, 28 * mm])
    total.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 12),
                               ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef2ff")),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [total, Spacer(1, 18),
              Paragraph(f"Thank you for shopping at {_esc(settings.SHOP_NAME)}!<br/>"
                        f"Returns accepted within {settings.RETURN_WINDOW_DAYS} days with this invoice.", small)]
    doc.build(story)
    return buf.getvalue()
