"""routers/shifts.py — Shift management"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import Optional
from database import get_db, Shift, Sale
from datetime import datetime

router = APIRouter(prefix="/api/shifts", tags=["shifts"])

class OpenShiftReq(BaseModel):
    cashier: str
    opening_cash: float = 0.0

class CloseShiftReq(BaseModel):
    shift_id: int
    closing_cash: float
    notes: Optional[str] = None

def fmt(dt, f="%Y-%m-%d %H:%M"):
    try: return dt.strftime(f) if dt else ""
    except: return ""

def shift_sales_stats(shift_id: int, db: Session):
    try:
        sales = db.query(Sale).filter(Sale.shift_id == shift_id, Sale.status == "مكتملة").all()
        total  = sum(s.total for s in sales)
        cash   = sum(s.amount_paid for s in sales if s.payment_method == "نقدي")
        breakdown = {}
        for s in sales:
            breakdown[s.payment_method] = round(breakdown.get(s.payment_method, 0) + s.amount_paid, 2)
        return sales, total, cash, breakdown
    except Exception:
        return [], 0.0, 0.0, {}

# ── GET /current — must come before /{id} if there were one ──────────────────
@router.get("/current")
def get_current(cashier: str, db: Session = Depends(get_db)):
    try:
        shift = db.query(Shift).filter(
            Shift.cashier == cashier, Shift.status == "open"
        ).order_by(Shift.opened_at.desc()).first()
        if not shift:
            return {"shift": None}
        sales, total_sales, cash_sales, _ = shift_sales_stats(shift.id, db)
        return {"shift": {
            "id": shift.id, "cashier": shift.cashier,
            "opening_cash": shift.opening_cash,
            "opened_at": fmt(shift.opened_at),
            "total_sales": total_sales,
            "cash_sales": cash_sales,
            "sales_count": len(sales),
            "expected_cash": round((shift.opening_cash or 0) + cash_sales, 2)
        }}
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})

@router.get("/history")
def shift_history(limit: int = 50, db: Session = Depends(get_db)):
    try:
        shifts = db.query(Shift).order_by(Shift.opened_at.desc()).limit(limit).all()
        return [{
            "id": s.id, "cashier": s.cashier,
            "opening_cash": s.opening_cash or 0,
            "closing_cash": s.closing_cash,
            "expected_cash": s.expected_cash,
            "difference": s.cash_difference,
            "total_sales": s.total_sales or 0,
            "sales_count": s.sales_count or 0,
            "status": s.status,
            "opened_at": fmt(s.opened_at),
            "closed_at": fmt(s.closed_at) if s.closed_at else None
        } for s in shifts]
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})

@router.post("/open")
def open_shift(data: OpenShiftReq, db: Session = Depends(get_db)):
    try:
        # Close any stale open shift for same cashier first (safety)
        existing = db.query(Shift).filter(
            Shift.cashier == data.cashier, Shift.status == "open"
        ).first()
        if existing:
            return JSONResponse(status_code=400, content={"detail": "يوجد وردية مفتوحة بالفعل — أغلقها أولاً"})
        shift = Shift(cashier=data.cashier, opening_cash=data.opening_cash)
        db.add(shift); db.commit(); db.refresh(shift)
        return {"id": shift.id, "message": "تم فتح الوردية"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})

@router.post("/close")
def close_shift(data: CloseShiftReq, db: Session = Depends(get_db)):
    try:
        shift = db.query(Shift).filter(
            Shift.id == data.shift_id, Shift.status == "open"
        ).first()
        if not shift:
            return JSONResponse(status_code=404, content={"detail": "الوردية غير موجودة أو مغلقة بالفعل"})
        sales, total_sales, cash_sales, breakdown = shift_sales_stats(shift.id, db)
        expected = round((shift.opening_cash or 0) + cash_sales, 2)
        shift.closing_cash    = data.closing_cash
        shift.expected_cash   = expected
        shift.cash_difference = round(data.closing_cash - expected, 2)
        shift.total_sales     = total_sales
        shift.sales_count     = len(sales)
        shift.notes           = data.notes
        shift.status          = "closed"
        shift.closed_at       = datetime.utcnow()
        db.commit()
        return {
            "message": "تم إغلاق الوردية",
            "summary": {
                "cashier": shift.cashier,
                "opened_at": fmt(shift.opened_at),
                "closed_at": fmt(shift.closed_at),
                "opening_cash": shift.opening_cash or 0,
                "closing_cash": shift.closing_cash,
                "expected_cash": expected,
                "difference": shift.cash_difference,
                "total_sales": total_sales,
                "sales_count": len(sales),
                "payment_breakdown": breakdown
            }
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": str(e)})
