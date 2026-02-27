"""routers/customers.py — Customer management + debt ledger"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from pydantic import BaseModel
from typing import Optional
from database import get_db, Customer, DebtPayment

router = APIRouter(prefix="/api/customers", tags=["customers"])

class CustomerCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None
    credit_limit: float = 0.0

class DebtPaymentCreate(BaseModel):
    customer_id: int
    amount: float
    sale_id: Optional[int] = None
    notes: Optional[str] = None

def get_customer_debt(customer_id: int, db: Session) -> float:
    """Use raw SQL so missing columns never cause a crash."""
    try:
        debt_row = db.execute(text(
            "SELECT COALESCE(SUM(debt_amount),0) FROM sales "
            "WHERE customer_id=:cid AND status='مكتملة'"
        ), {"cid": customer_id}).scalar() or 0.0
        paid_row = db.execute(text(
            "SELECT COALESCE(SUM(amount),0) FROM debt_payments WHERE customer_id=:cid"
        ), {"cid": customer_id}).scalar() or 0.0
        return round(float(debt_row) - float(paid_row), 2)
    except Exception:
        return 0.0

def fmt_date(dt, fmt="%Y-%m-%d"):
    try:
        return dt.strftime(fmt) if dt else ""
    except Exception:
        return ""

# ── Must be before /{customer_id} ────────────────────────────────────────────
@router.get("/debt/summary")
def debt_summary(db: Session = Depends(get_db)):
    try:
        rows = db.execute(text(
            "SELECT id, name, phone FROM customers WHERE is_active=1"
        )).fetchall()
        debtors, total = [], 0.0
        for row in rows:
            d = get_customer_debt(row[0], db)
            if d > 0:
                debtors.append({"id": row[0], "name": row[1], "phone": row[2] or "", "debt": d})
                total += d
        debtors.sort(key=lambda x: x["debt"], reverse=True)
        return {"total_outstanding": round(total, 2), "debtors": debtors, "count": len(debtors)}
    except Exception as e:
        return {"total_outstanding": 0.0, "debtors": [], "count": 0, "error": str(e)}

@router.get("")
@router.get("/")
def list_customers(search: str = "", db: Session = Depends(get_db)):
    try:
        q = db.query(Customer).filter(Customer.is_active == True)
        if search:
            q = q.filter(Customer.name.contains(search) | Customer.phone.contains(search))
        result = []
        for c in q.order_by(Customer.name).all():
            result.append({
                "id": c.id, "name": c.name,
                "phone": c.phone or "", "address": c.address or "",
                "notes": c.notes or "", "credit_limit": c.credit_limit,
                "outstanding_debt": get_customer_debt(c.id, db),
                "created_at": fmt_date(c.created_at)
            })
        return result
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})

@router.get("/{customer_id}")
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    c = db.query(Customer).filter_by(id=customer_id).first()
    if not c:
        return JSONResponse(status_code=404, content={"detail": "غير موجود"})
    try:
        sales = db.execute(text(
            "SELECT id, invoice_number, total, COALESCE(debt_amount,0) as debt_amount, "
            "payment_method, created_at, status FROM sales "
            "WHERE customer_id=:cid ORDER BY created_at DESC LIMIT 30"
        ), {"cid": customer_id}).fetchall()
        payments = db.query(DebtPayment).filter_by(customer_id=customer_id)\
            .order_by(DebtPayment.created_at.desc()).all()
        return {
            "id": c.id, "name": c.name, "phone": c.phone or "",
            "address": c.address or "", "notes": c.notes or "",
            "credit_limit": c.credit_limit,
            "outstanding_debt": get_customer_debt(c.id, db),
            "sales": [{
                "id": r[0], "invoice_number": r[1], "total": r[2],
                "debt_amount": r[3], "payment_method": r[4],
                "created_at": str(r[5])[:16], "status": r[6]
            } for r in sales],
            "payments": [{
                "id": p.id, "amount": p.amount,
                "notes": p.notes or "",
                "created_at": fmt_date(p.created_at, "%Y-%m-%d %H:%M")
            } for p in payments]
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})

@router.post("")
@router.post("/")
def create_customer(data: CustomerCreate, db: Session = Depends(get_db)):
    c = Customer(**data.dict())
    db.add(c); db.commit(); db.refresh(c)
    return {"id": c.id, "message": "تم إضافة العميل"}

@router.put("/{customer_id}")
def update_customer(customer_id: int, data: CustomerCreate, db: Session = Depends(get_db)):
    c = db.query(Customer).filter_by(id=customer_id).first()
    if not c:
        return JSONResponse(status_code=404, content={"detail": "غير موجود"})
    for k, v in data.dict().items():
        setattr(c, k, v)
    db.commit()
    return {"message": "تم التعديل"}

@router.delete("/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)):
    c = db.query(Customer).filter_by(id=customer_id).first()
    if c:
        c.is_active = False; db.commit()
    return {"message": "تم الحذف"}

@router.post("/debt-payment")
def record_debt_payment(data: DebtPaymentCreate, db: Session = Depends(get_db)):
    c = db.query(Customer).filter_by(id=data.customer_id).first()
    if not c:
        return JSONResponse(status_code=404, content={"detail": "العميل غير موجود"})
    if data.amount <= 0:
        return JSONResponse(status_code=400, content={"detail": "المبلغ يجب أن يكون أكبر من صفر"})
    outstanding = get_customer_debt(data.customer_id, db)
    p = DebtPayment(customer_id=data.customer_id, sale_id=data.sale_id,
                    amount=data.amount, notes=data.notes)
    db.add(p); db.commit()
    return {"message": "تم تسجيل الدفعة",
            "remaining_debt": max(round(outstanding - data.amount, 2), 0)}
