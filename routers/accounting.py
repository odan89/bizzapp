"""routers/accounting.py — Accounting / Expenses / P&L endpoints"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, date
from database import get_db, Expense, Sale, SaleItem, SaleReturn

router = APIRouter(prefix="/api/accounting", tags=["accounting"])


class ExpenseCreate(BaseModel):
    title: str
    category: str = "عام"
    amount: float
    description: Optional[str] = None
    date: Optional[str] = None   # YYYY-MM-DD, defaults to today


def expense_to_dict(e: Expense):
    return {
        "id": e.id,
        "title": e.title,
        "category": e.category,
        "amount": e.amount,
        "description": e.description,
        "created_at": e.created_at.strftime("%Y-%m-%d %H:%M"),
    }


@router.get("/expenses")
def get_expenses(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db)
):
    q = db.query(Expense)
    if start_date:
        q = q.filter(Expense.created_at >= datetime.strptime(start_date, "%Y-%m-%d"))
    if end_date:
        q = q.filter(Expense.created_at <= datetime.strptime(end_date + " 23:59:59", "%Y-%m-%d %H:%M:%S"))
    if category:
        q = q.filter(Expense.category == category)
    expenses = q.order_by(Expense.created_at.desc()).all()
    return [expense_to_dict(e) for e in expenses]


@router.post("/expenses")
def create_expense(data: ExpenseCreate, db: Session = Depends(get_db)):
    created_at = datetime.utcnow()
    if data.date:
        try:
            created_at = datetime.strptime(data.date, "%Y-%m-%d")
        except ValueError:
            pass
    e = Expense(
        title=data.title,
        category=data.category,
        amount=data.amount,
        description=data.description,
        created_at=created_at,
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return expense_to_dict(e)


@router.put("/expenses/{expense_id}")
def update_expense(expense_id: int, data: ExpenseCreate, db: Session = Depends(get_db)):
    e = db.query(Expense).filter(Expense.id == expense_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="المصروف غير موجود")
    e.title = data.title
    e.category = data.category
    e.amount = data.amount
    e.description = data.description
    db.commit()
    db.refresh(e)
    return expense_to_dict(e)


@router.delete("/expenses/{expense_id}")
def delete_expense(expense_id: int, db: Session = Depends(get_db)):
    e = db.query(Expense).filter(Expense.id == expense_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="المصروف غير موجود")
    db.delete(e)
    db.commit()
    return {"message": "تم حذف المصروف"}


@router.get("/expense-categories")
def get_expense_categories(db: Session = Depends(get_db)):
    cats = db.query(Expense.category).distinct().all()
    default = ["إيجار", "رواتب", "كهرباء وماء", "نقل", "صيانة", "مشتريات", "عام"]
    existing = [c[0] for c in cats]
    all_cats = list(set(default + existing))
    return sorted(all_cats)


@router.get("/profit-loss")
def profit_loss(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Full P&L report for a date range"""
    # Default to current month
    if not start_date:
        today = date.today()
        start_date = today.replace(day=1).strftime("%Y-%m-%d")
    if not end_date:
        end_date = date.today().strftime("%Y-%m-%d")

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date + " 23:59:59", "%Y-%m-%d %H:%M:%S")

    # Revenue from completed + partially-returned sales (returns reduce net revenue)
    sales = db.query(Sale).filter(
        Sale.created_at >= start_dt,
        Sale.created_at <= end_dt,
        Sale.status.in_(["مكتملة", "مرتجعة جزئياً"])
    ).all()

    returned_amounts = sum(sum(r.refund_amount for r in s.returns) for s in sales)
    total_revenue = sum(s.total for s in sales) - returned_amounts
    total_cost_of_goods = sum(
        sum(i.cost_price * i.quantity for i in s.items)
        for s in sales
    )
    gross_profit = total_revenue - total_cost_of_goods

    # Expenses
    expenses = db.query(Expense).filter(
        Expense.created_at >= start_dt,
        Expense.created_at <= end_dt
    ).all()
    total_expenses = sum(e.amount for e in expenses)

    # Expense breakdown by category
    expense_by_cat = {}
    for e in expenses:
        expense_by_cat[e.category] = expense_by_cat.get(e.category, 0) + e.amount

    net_profit = gross_profit - total_expenses

    return {
        "period": {"start": start_date, "end": end_date},
        "revenue": {
            "total_revenue": total_revenue,
            "sales_count": len(sales),
        },
        "cost_of_goods": total_cost_of_goods,
        "gross_profit": gross_profit,
        "gross_margin_pct": round((gross_profit / total_revenue * 100) if total_revenue else 0, 1),
        "expenses": {
            "total": total_expenses,
            "by_category": expense_by_cat,
        },
        "net_profit": net_profit,
        "net_margin_pct": round((net_profit / total_revenue * 100) if total_revenue else 0, 1),
    }


@router.get("/cashflow")
def cashflow(start_date: Optional[str] = None, end_date: Optional[str] = None,
             db: Session = Depends(get_db)):
    """Daily cash-in vs cash-out for the period"""
    if not start_date:
        today = date.today()
        start_date = today.replace(day=1).strftime("%Y-%m-%d")
    if not end_date:
        end_date = date.today().strftime("%Y-%m-%d")

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date + " 23:59:59", "%Y-%m-%d %H:%M:%S")

    sales = db.query(Sale).filter(
        Sale.created_at >= start_dt,
        Sale.created_at <= end_dt,
        Sale.status.in_(["مكتملة", "مرتجعة جزئياً"])
    ).all()
    expenses = db.query(Expense).filter(
        Expense.created_at >= start_dt,
        Expense.created_at <= end_dt
    ).all()

    days = {}
    for s in sales:
        d = s.created_at.strftime("%Y-%m-%d")
        if d not in days:
            days[d] = {"date": d, "income": 0, "expenses": 0}
        net = s.total - sum(r.refund_amount for r in s.returns)
        days[d]["income"] += net

    for e in expenses:
        d = e.created_at.strftime("%Y-%m-%d")
        if d not in days:
            days[d] = {"date": d, "income": 0, "expenses": 0}
        days[d]["expenses"] += e.amount

    result = sorted(days.values(), key=lambda x: x["date"])
    for row in result:
        row["net"] = row["income"] - row["expenses"]
    return result
