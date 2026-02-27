"""routers/sales.py — Sales / POS endpoints"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, date
import uuid
from database import get_db, Sale, SaleItem, Product, StockMovement, SaleReturn, SaleReturnItem

router = APIRouter(prefix="/api/sales", tags=["sales"])


class SaleItemIn(BaseModel):
    product_id: int
    quantity: float
    unit_price: float
    discount: float = 0.0


class SaleCreate(BaseModel):
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_id: Optional[int] = None
    items: List[SaleItemIn]
    discount: float = 0.0
    tax: float = 0.0
    amount_paid: float = 0.0
    payment_method: str = "نقدي"
    notes: Optional[str] = None
    shift_id: Optional[int] = None
    cashier: Optional[str] = None


def sale_to_dict(s: Sale):
    return {
        "id": s.id,
        "invoice_number": s.invoice_number,
        "customer_name": s.customer_name,
        "customer_phone": s.customer_phone,
        "subtotal": s.subtotal,
        "discount": s.discount,
        "tax": s.tax,
        "total": s.total,
        "amount_paid": s.amount_paid,
        "change_due": s.change_due,
        "payment_method": s.payment_method,
        "notes": s.notes,
        "status": s.status,
        "created_at": s.created_at.strftime("%Y-%m-%d %H:%M"),
        "items": [{
            "id": i.id,
            "product_id": i.product_id,
            "product_name": i.product_name,
            "quantity": i.quantity,
            "unit_price": i.unit_price,
            "discount": i.discount,
            "total": i.total,
        } for i in s.items],
        "returns": [{
            "id": r.id,
            "invoice_number": r.invoice_number,
            "refund_amount": r.refund_amount,
            "refund_method": r.refund_method,
            "reason": r.reason,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
            "created_by": r.created_by,
            "items": [{
                "product_name": ri.product_name,
                "quantity": ri.quantity,
                "unit_price": ri.unit_price,
                "total": ri.total,
            } for ri in r.items],
        } for r in (s.returns or [])],
        "returned_total": sum(r.refund_amount for r in (s.returns or [])),
    }


def generate_invoice_number():
    now = datetime.now()
    return f"INV-{now.strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}"


@router.post("/")
def create_sale(data: SaleCreate, db: Session = Depends(get_db)):
    if not data.items:
        raise HTTPException(status_code=400, detail="لا توجد منتجات في الفاتورة")

    subtotal = 0.0
    sale_items = []

    for item_in in data.items:
        product = db.query(Product).filter(Product.id == item_in.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"المنتج {item_in.product_id} غير موجود")
        if product.quantity < item_in.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"الكمية غير كافية للمنتج: {product.name} (متاح: {product.quantity})"
            )
        item_total = (item_in.unit_price * item_in.quantity) - item_in.discount
        subtotal += item_total
        sale_items.append((product, item_in, item_total))

    total = subtotal - data.discount + data.tax
    change = data.amount_paid - total

    # Handle آجل (credit) sales - amount paid may be less than total
    debt_amount = max(total - data.amount_paid, 0) if data.payment_method == 'آجل' else 0.0

    # If customer_id given, pull customer name
    customer_name = data.customer_name
    if data.customer_id:
        from database import Customer
        cust = db.query(Customer).filter_by(id=data.customer_id).first()
        if cust:
            customer_name = cust.name

    sale = Sale(
        invoice_number=generate_invoice_number(),
        customer_id=data.customer_id,
        customer_name=customer_name,
        customer_phone=data.customer_phone,
        subtotal=subtotal,
        discount=data.discount,
        tax=data.tax,
        total=total,
        amount_paid=data.amount_paid,
        change_due=max(change, 0),
        debt_amount=debt_amount,
        payment_method=data.payment_method,
        notes=data.notes,
        shift_id=data.shift_id,
        cashier=data.cashier,
    )
    db.add(sale)
    db.flush()

    for product, item_in, item_total in sale_items:
        si = SaleItem(
            sale_id=sale.id,
            product_id=product.id,
            product_name=product.name,
            quantity=item_in.quantity,
            unit_price=item_in.unit_price,
            cost_price=product.cost_price,
            discount=item_in.discount,
            total=item_total,
        )
        db.add(si)
        # Deduct stock
        product.quantity -= item_in.quantity
        move = StockMovement(
            product_id=product.id,
            move_type="صادر",
            quantity=item_in.quantity,
            reference=sale.invoice_number
        )
        db.add(move)

    # Update shift totals if linked
    if data.shift_id:
        from database import Shift
        shift = db.query(Shift).filter_by(id=data.shift_id, status='open').first()
        if shift:
            shift.total_sales = (shift.total_sales or 0) + total
            shift.sales_count = (shift.sales_count or 0) + 1

    db.commit()
    db.refresh(sale)
    return sale_to_dict(sale)


@router.get("/")
def get_sales(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    q = db.query(Sale)
    if start_date:
        q = q.filter(Sale.created_at >= datetime.strptime(start_date, "%Y-%m-%d"))
    if end_date:
        q = q.filter(Sale.created_at <= datetime.strptime(end_date + " 23:59:59", "%Y-%m-%d %H:%M:%S"))
    if status:
        q = q.filter(Sale.status == status)
    if search:
        q = q.filter(
            Sale.invoice_number.ilike(f"%{search}%") |
            Sale.customer_name.ilike(f"%{search}%")
        )
    sales = q.order_by(Sale.created_at.desc()).limit(500).all()
    return [sale_to_dict(s) for s in sales]


@router.get("/{sale_id}")
def get_sale(sale_id: int, db: Session = Depends(get_db)):
    s = db.query(Sale).filter(Sale.id == sale_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="الفاتورة غير موجودة")
    return sale_to_dict(s)


@router.post("/{sale_id}/cancel")
def cancel_sale(sale_id: int, db: Session = Depends(get_db)):
    s = db.query(Sale).filter(Sale.id == sale_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="الفاتورة غير موجودة")
    if s.status == "ملغاة":
        raise HTTPException(status_code=400, detail="الفاتورة ملغاة مسبقاً")
    # Restore stock
    for item in s.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if product:
            product.quantity += item.quantity
            move = StockMovement(
                product_id=product.id,
                move_type="وارد",
                quantity=item.quantity,
                reference=f"إلغاء {s.invoice_number}"
            )
            db.add(move)
    s.status = "ملغاة"
    db.commit()
    return {"message": "تم إلغاء الفاتورة واسترجاع المخزون"}


class ReturnItemIn(BaseModel):
    sale_item_id: int
    product_id: int
    product_name: str
    quantity: float
    unit_price: float

class SaleReturnCreate(BaseModel):
    items: List[ReturnItemIn]
    reason: Optional[str] = None
    refund_method: str = "نقدي"
    created_by: Optional[str] = None


@router.post("/{sale_id}/return")
def create_return(sale_id: int, data: SaleReturnCreate, db: Session = Depends(get_db)):
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="الفاتورة غير موجودة")
    if sale.status == "ملغاة":
        raise HTTPException(status_code=400, detail="لا يمكن ارجاع فاتورة ملغاة")
    if not data.items:
        raise HTTPException(status_code=400, detail="يرجى تحديد المنتجات المرتجعة")

    # Validate quantities against original sale items
    for ri in data.items:
        orig = db.query(SaleItem).filter(SaleItem.id == ri.sale_item_id).first()
        if not orig:
            raise HTTPException(status_code=404, detail=f"عنصر الفاتورة غير موجود")
        # How much already returned for this item?
        already_returned = sum(
            x.quantity for x in db.query(SaleReturnItem)
            .join(SaleReturn)
            .filter(SaleReturnItem.sale_item_id == ri.sale_item_id)
            .all()
        )
        available = orig.quantity - already_returned
        if ri.quantity > available:
            raise HTTPException(
                status_code=400,
                detail=f"الكمية المطلوبة ({ri.quantity}) تتجاوز المتاح للإرجاع ({available}) للمنتج: {ri.product_name}"
            )

    # Create return record
    now = datetime.now()
    ret = SaleReturn(
        sale_id=sale_id,
        invoice_number=f"RET-{now.strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}",
        reason=data.reason,
        refund_method=data.refund_method,
        created_by=data.created_by,
        created_at=now,
    )
    db.add(ret)
    db.flush()

    refund_total = 0.0
    for ri in data.items:
        item_total = ri.quantity * ri.unit_price
        refund_total += item_total
        ret_item = SaleReturnItem(
            return_id=ret.id,
            sale_item_id=ri.sale_item_id,
            product_id=ri.product_id,
            product_name=ri.product_name,
            quantity=ri.quantity,
            unit_price=ri.unit_price,
            total=item_total,
        )
        db.add(ret_item)
        # Restore stock
        product = db.query(Product).filter(Product.id == ri.product_id).first()
        if product:
            product.quantity += ri.quantity
            db.add(StockMovement(
                product_id=ri.product_id,
                move_type="وارد",
                quantity=ri.quantity,
                reference=f"مرتجع {sale.invoice_number}"
            ))

    ret.refund_amount = refund_total

    # Check if entire sale is returned — mark as مرتجعة
    total_sold = sum(i.quantity for i in sale.items)
    total_returned = sum(
        x.quantity
        for r in db.query(SaleReturn).filter(SaleReturn.sale_id == sale_id).all()
        for x in r.items
    ) + sum(ri.quantity for ri in data.items)

    if total_returned >= total_sold:
        sale.status = "مرتجعة"
    else:
        sale.status = "مرتجعة جزئياً"

    # Update shift totals if linked
    if sale.shift_id:
        from database import Shift
        shift = db.query(Shift).filter_by(id=sale.shift_id).first()
        if shift:
            shift.total_sales = max(0, (shift.total_sales or 0) - refund_total)

    db.commit()
    db.refresh(ret)
    return {
        "id": ret.id,
        "invoice_number": ret.invoice_number,
        "refund_amount": refund_total,
        "message": f"تم الإرجاع بنجاح — المبلغ المسترد: {refund_total:.2f} د.ل"
    }


@router.get("/{sale_id}/returnable")
def get_returnable_items(sale_id: int, db: Session = Depends(get_db)):
    """Returns items with remaining returnable quantities."""
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="الفاتورة غير موجودة")
    result = []
    for item in sale.items:
        already = sum(
            x.quantity for x in db.query(SaleReturnItem)
            .join(SaleReturn)
            .filter(SaleReturnItem.sale_item_id == item.id)
            .all()
        )
        remaining = item.quantity - already
        if remaining > 0:
            result.append({
                "sale_item_id": item.id,
                "product_id": item.product_id,
                "product_name": item.product_name,
                "original_qty": item.quantity,
                "returned_qty": already,
                "returnable_qty": remaining,
                "unit_price": item.unit_price,
            })
    return result


@router.get("/stats/today")
def today_stats(db: Session = Depends(get_db)):
    today = date.today()
    start = datetime.combine(today, datetime.min.time())
    end = datetime.combine(today, datetime.max.time())
    sales = db.query(Sale).filter(
        Sale.created_at >= start,
        Sale.created_at <= end,
        Sale.status.in_(["مكتملة", "مرتجعة جزئياً"])
    ).all()
    returned = sum(sum(r.refund_amount for r in s.returns) for s in sales)
    total_revenue = sum(s.total for s in sales) - returned
    total_cost = sum(
        sum(i.cost_price * i.quantity for i in s.items)
        for s in sales
    )
    return {
        "count": len(sales),
        "revenue": total_revenue,
        "cost": total_cost,
        "profit": total_revenue - total_cost,
        "returned": returned,
    }
