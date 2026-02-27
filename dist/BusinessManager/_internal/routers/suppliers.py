"""routers/suppliers.py — Suppliers + purchase orders"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from database import get_db, Supplier, PurchaseOrder, PurchaseOrderItem, Product, StockMovement
from datetime import datetime
import random, string

router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])

class SupplierCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None

class POItemIn(BaseModel):
    product_id: Optional[int] = None
    product_name: str
    quantity: float
    unit_cost: float

class PurchaseOrderCreate(BaseModel):
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    items: List[POItemIn]
    amount_paid: float = 0.0
    notes: Optional[str] = None
    update_stock: bool = True
    update_cost: bool = False

def gen_po():
    return f"PO-{datetime.now().strftime('%Y%m%d')}-{''.join(random.choices(string.ascii_uppercase+string.digits,k=4))}"

@router.get("/")
def list_suppliers(db: Session = Depends(get_db)):
    return [{"id":s.id,"name":s.name,"phone":s.phone or "","address":s.address or "","notes":s.notes or ""} for s in db.query(Supplier).filter(Supplier.is_active==True).order_by(Supplier.name).all()]

@router.post("/")
def create_supplier(data: SupplierCreate, db: Session = Depends(get_db)):
    s = Supplier(**data.dict()); db.add(s); db.commit(); db.refresh(s)
    return {"id":s.id,"message":"تم إضافة المورد"}

@router.put("/{sid}")
def update_supplier(sid: int, data: SupplierCreate, db: Session = Depends(get_db)):
    s = db.query(Supplier).filter_by(id=sid).first()
    if not s: return JSONResponse(status_code=404, content={"detail":"غير موجود"})
    for k,v in data.dict().items(): setattr(s,k,v)
    db.commit(); return {"message":"تم التعديل"}

@router.delete("/{sid}")
def delete_supplier(sid: int, db: Session = Depends(get_db)):
    s = db.query(Supplier).filter_by(id=sid).first()
    if s: s.is_active=False; db.commit()
    return {"message":"تم الحذف"}

@router.get("/purchase-orders")
def list_pos(db: Session = Depends(get_db)):
    orders = db.query(PurchaseOrder).order_by(PurchaseOrder.created_at.desc()).limit(100).all()
    return [{"id":o.id,"order_number":o.order_number,"supplier_name":o.supplier_name or "—","total":o.total,"amount_paid":o.amount_paid,"balance":round(o.total-o.amount_paid,2),"status":o.status,"items_count":len(o.items),"created_at":o.created_at.strftime("%Y-%m-%d %H:%M")} for o in orders]

@router.post("/purchase-orders")
def create_po(data: PurchaseOrderCreate, db: Session = Depends(get_db)):
    sup_name = data.supplier_name
    if data.supplier_id:
        s = db.query(Supplier).filter_by(id=data.supplier_id).first()
        if s: sup_name = s.name
    total = sum(i.quantity*i.unit_cost for i in data.items)
    po = PurchaseOrder(order_number=gen_po(),supplier_id=data.supplier_id,supplier_name=sup_name,total=total,amount_paid=data.amount_paid,notes=data.notes,status="مكتملة")
    db.add(po); db.flush()
    for item in data.items:
        db.add(PurchaseOrderItem(order_id=po.id,product_id=item.product_id,product_name=item.product_name,quantity=item.quantity,unit_cost=item.unit_cost,total=round(item.quantity*item.unit_cost,2)))
        if data.update_stock and item.product_id:
            p = db.query(Product).filter_by(id=item.product_id).first()
            if p:
                p.quantity += item.quantity
                if data.update_cost: p.cost_price = item.unit_cost
                db.add(StockMovement(product_id=item.product_id,move_type="وارد",quantity=item.quantity,reference=po.order_number,notes=f"أمر شراء: {po.order_number}"))
    db.commit()
    return {"id":po.id,"order_number":po.order_number,"total":total,"message":"تم إنشاء أمر الشراء"}
