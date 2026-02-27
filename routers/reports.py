"""routers/reports.py — PDF generation and analytics reports"""

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from datetime import datetime, date
import os, uuid
from database import get_db, Sale, SaleItem, Product, Expense, BusinessSettings, SaleReturn

router = APIRouter(prefix="/api/reports", tags=["reports"])
REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports")
STATIC_DIR  = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
os.makedirs(REPORTS_DIR, exist_ok=True)


def get_settings(db: Session):
    s = db.query(BusinessSettings).first()
    return s or BusinessSettings()


def find_arabic_font() -> str | None:
    """Look for an Arabic TTF font in the static folder."""
    candidates = [
        "Amiri-Regular.ttf",
        "Cairo-Regular.ttf",
        "NotoSansArabic-Regular.ttf",
        "arial.ttf",
        "Arial.ttf",
    ]
    for name in candidates:
        path = os.path.join(STATIC_DIR, name)
        if os.path.exists(path):
            return path
    # Also check Windows fonts folder
    win_fonts = r"C:\Windows\Fonts"
    for name in ["arial.ttf", "Arial.ttf", "tahoma.ttf", "Tahoma.ttf"]:
        path = os.path.join(win_fonts, name)
        if os.path.exists(path):
            return path
    return None


def register_arabic_font():
    """Register Arabic font with ReportLab. Returns font name to use."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    font_path = find_arabic_font()
    if font_path:
        try:
            pdfmetrics.registerFont(TTFont("ArabicFont", font_path))
            return "ArabicFont"
        except Exception:
            pass
    return "Helvetica"  # fallback — no Arabic but at least it won't crash


def reshape_arabic(text: str) -> str:
    """Reshape Arabic text for correct RTL rendering in PDF."""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        reshaped = arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except Exception:
        return str(text)


# ──────────────────────────────────────────
# INVOICE PDF
# ──────────────────────────────────────────
@router.get("/invoice/{sale_id}")
def generate_invoice_pdf(sale_id: int, db: Session = Depends(get_db)):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import cm
    except ImportError as e:
        return {"error": f"ReportLab not installed: {e}"}

    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        return {"error": "Invoice not found"}

    settings = get_settings(db)
    font_name = register_arabic_font()

    def ar(text):
        return reshape_arabic(str(text))

    fname = f"invoice_{sale.invoice_number}_{uuid.uuid4().hex[:6]}.pdf"
    fpath = os.path.join(REPORTS_DIR, fname)

    doc = SimpleDocTemplate(
        fpath, pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

    ar_style = ParagraphStyle(
        'Arabic', fontName=font_name, fontSize=11,
        alignment=2, leading=18
    )
    title_style = ParagraphStyle(
        'Title', fontName=font_name, fontSize=18,
        alignment=1, spaceAfter=6, leading=24
    )
    bold_style = ParagraphStyle(
        'Bold', fontName=font_name, fontSize=12,
        alignment=2, leading=18
    )

    story = []

    # ── Header ──
    story.append(Paragraph(ar(settings.business_name), title_style))
    story.append(Paragraph(ar(settings.address), ar_style))
    if settings.phone:
        story.append(Paragraph(ar(f"Tel: {settings.phone}"), ar_style))
    story.append(Spacer(1, 0.5*cm))

    # ── Invoice meta ──
    meta_data = [
        [ar("Invoice Number / رقم الفاتورة"), ar(sale.invoice_number)],
        [ar("Date / التاريخ"), ar(sale.created_at.strftime("%Y-%m-%d %H:%M"))],
        [ar("Payment / الدفع"), ar(sale.payment_method)],
    ]
    if sale.customer_name:
        meta_data.insert(0, [ar("Customer / العميل"), ar(sale.customer_name)])

    meta_table = Table(meta_data, colWidths=[6*cm, 9*cm])
    meta_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f5f5f5')),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Items table ──
    headers = [
        ar("Total / الإجمالي"),
        ar("Price / السعر"),
        ar("Qty / الكمية"),
        ar("Product / المنتج"),
        ar("#"),
    ]
    rows = [headers]
    for idx, item in enumerate(sale.items, 1):
        rows.append([
            ar(f"{item.total:.2f} {settings.currency}"),
            ar(f"{item.unit_price:.2f}"),
            ar(str(item.quantity)),
            ar(item.product_name),
            ar(str(idx)),
        ])

    items_table = Table(rows, colWidths=[3.5*cm, 3*cm, 2*cm, 5.5*cm, 1.5*cm])
    items_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9f9f9')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Totals ──
    totals = []
    if sale.discount > 0:
        totals.append([ar(f"{sale.discount:.2f} {settings.currency}"), ar("Discount / الخصم")])
    if sale.tax > 0:
        totals.append([ar(f"{sale.tax:.2f} {settings.currency}"), ar("Tax / الضريبة")])
    totals.append([ar(f"{sale.total:.2f} {settings.currency}"), ar("Total / الإجمالي الكلي")])
    totals.append([ar(f"{sale.amount_paid:.2f} {settings.currency}"), ar("Paid / المدفوع")])
    totals.append([ar(f"{sale.change_due:.2f} {settings.currency}"), ar("Change / الباقي")])

    totals_table = Table(totals, colWidths=[4.5*cm, 5*cm], hAlign='RIGHT')
    totals_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name),
        ('FONTSIZE', (0, 0), (-1, -2), 10),
        ('FONTSIZE', (0, -3), (-1, -3), 12),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('BACKGROUND', (0, -3), (-1, -3), colors.HexColor('#27ae60')),
        ('TEXTCOLOR', (0, -3), (-1, -3), colors.white),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 0.8*cm))

    # ── Footer ──
    if settings.invoice_footer:
        story.append(Paragraph(ar(settings.invoice_footer),
                                ParagraphStyle('footer', fontName=font_name,
                                               fontSize=10, alignment=1)))

    doc.build(story)
    return FileResponse(
        fpath,
        media_type="application/pdf",
        filename=f"Invoice-{sale.invoice_number}.pdf"
    )


# ──────────────────────────────────────────
# ANALYTICS
# ──────────────────────────────────────────
@router.get("/top-products")
def top_products(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 10,
    db: Session = Depends(get_db)
):
    if not start_date:
        today = date.today()
        start_date = today.replace(day=1).strftime("%Y-%m-%d")
    if not end_date:
        end_date = date.today().strftime("%Y-%m-%d")

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt   = datetime.strptime(end_date + " 23:59:59", "%Y-%m-%d %H:%M:%S")

    results = (
        db.query(
            SaleItem.product_name,
            func.sum(SaleItem.quantity).label("total_qty"),
            func.sum(SaleItem.total).label("total_revenue"),
        )
        .join(Sale)
        .filter(Sale.created_at >= start_dt, Sale.created_at <= end_dt, Sale.status.in_(["مكتملة", "مرتجعة جزئياً"]))
        .group_by(SaleItem.product_name)
        .order_by(func.sum(SaleItem.total).desc())
        .limit(limit)
        .all()
    )
    return [{"product": r[0], "quantity": r[1], "revenue": r[2]} for r in results]


@router.get("/inventory-value")
def inventory_value(db: Session = Depends(get_db)):
    products = db.query(Product).filter(Product.is_active == True).all()
    total_cost   = sum(p.cost_price   * p.quantity for p in products)
    total_retail = sum(p.selling_price * p.quantity for p in products)
    return {
        "total_cost_value":   total_cost,
        "total_retail_value": total_retail,
        "potential_profit":   total_retail - total_cost,
        "product_count":      len(products),
    }


@router.get("/daily-sales")
def daily_sales(days: int = 30, db: Session = Depends(get_db)):
    from datetime import timedelta
    today = date.today()
    start = datetime.combine(today - timedelta(days=days), datetime.min.time())

    sales = db.query(Sale).filter(
        Sale.created_at >= start,
        Sale.status.in_(["مكتملة", "مرتجعة جزئياً"])
    ).all()

    days_map = {}
    for s in sales:
        d = s.created_at.strftime("%Y-%m-%d")
        if d not in days_map:
            days_map[d] = {"date": d, "revenue": 0, "count": 0}
        returned = sum(r.refund_amount for r in s.returns)
        net = s.total - returned
        days_map[d]["revenue"] += net
        days_map[d]["count"]   += 1

    return sorted(days_map.values(), key=lambda x: x["date"])
