"""routers/inventory.py — Inventory with image support"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import get_db, Product, Category, StockMovement

router = APIRouter(prefix="/api/inventory", tags=["inventory"])

class ProductCreate(BaseModel):
    name: str
    sku: Optional[str] = None
    barcode: Optional[str] = None
    category_id: Optional[int] = None
    cost_price: float = 0.0
    selling_price: float = 0.0
    quantity: float = 0.0
    unit: str = "قطعة"
    low_stock_threshold: float = 5.0
    production_date: Optional[str] = None
    expiry_date: Optional[str] = None

class ProductUpdate(ProductCreate):
    is_active: Optional[bool] = True

class StockAdjust(BaseModel):
    product_id: int
    quantity: float
    move_type: str = "تعديل"
    notes: Optional[str] = None

class ImageUpload(BaseModel):
    product_id: int
    image_data: str   # full base64 data URI, e.g. "data:image/jpeg;base64,..."

def p_dict(p: Product, include_image: bool = True):
    margin = round((p.selling_price - p.cost_price) / p.selling_price * 100, 1) if p.selling_price > 0 else 0
    return {
        "id": p.id, "name": p.name, "sku": p.sku, "barcode": p.barcode,
        "category_id": p.category_id,
        "category_name": p.category.name if p.category else "",
        "cost_price": p.cost_price, "selling_price": p.selling_price,
        "quantity": p.quantity, "unit": p.unit,
        "low_stock_threshold": p.low_stock_threshold,
        "is_active": p.is_active,
        "is_low_stock": p.quantity <= p.low_stock_threshold,
        "margin_pct": margin,
        "has_image": bool(p.image_data),
        # Only return the image if requested (avoids bloating list responses)
        "image_data": p.image_data if include_image else None,
        "created_at": p.created_at.strftime("%Y-%m-%d") if p.created_at else "",
        "production_date": p.production_date or "",
        "expiry_date": p.expiry_date or ""
    }

@router.get("/products/expiring")
def get_expiring_products(days: int = 30, db: Session = Depends(get_db)):
    from datetime import datetime, timedelta
    from sqlalchemy import text as sql_text
    cutoff = (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")
    today  = datetime.utcnow().strftime("%Y-%m-%d")
    products = db.query(Product).filter(
        Product.is_active == True,
        Product.expiry_date != None,
        Product.expiry_date != "",
        Product.expiry_date <= cutoff
    ).order_by(Product.expiry_date).all()
    result = []
    for p in products:
        exp = p.expiry_date
        expired = exp < today
        days_left = (datetime.strptime(exp, "%Y-%m-%d") - datetime.utcnow()).days if exp else 0
        d = p_dict(p, include_image=False)
        d["days_left"] = days_left
        d["expired"]   = expired
        result.append(d)
    return result

@router.get("/products")
def get_products(
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    low_stock: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    q = db.query(Product).filter(Product.is_active == True)
    if search:
        q = q.filter(
            Product.name.ilike(f"%{search}%") |
            Product.barcode.ilike(f"%{search}%") |
            Product.sku.ilike(f"%{search}%")
        )
    if category_id:
        q = q.filter(Product.category_id == category_id)
    products = q.all()
    if low_stock:
        products = [p for p in products if p.quantity <= p.low_stock_threshold]
    # Include images in list — needed for POS cards
    return [p_dict(p, include_image=True) for p in products]

@router.get("/products/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")
    return p_dict(p, include_image=True)

@router.post("/products")
def create_product(data: ProductCreate, db: Session = Depends(get_db)):
    if data.sku and db.query(Product).filter_by(sku=data.sku).first():
        raise HTTPException(status_code=400, detail="رمز المنتج مستخدم مسبقاً")
    p = Product(**data.dict())
    db.add(p); db.commit(); db.refresh(p)
    if data.quantity > 0:
        db.add(StockMovement(product_id=p.id, move_type="وارد",
                             quantity=data.quantity, reference="رصيد افتتاحي"))
        db.commit()
    return p_dict(p)

@router.put("/products/{product_id}")
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")
    old_qty = p.quantity
    for k, v in data.dict().items():
        setattr(p, k, v)
    db.commit()
    if old_qty != data.quantity:
        db.add(StockMovement(product_id=p.id, move_type="تعديل",
                             quantity=data.quantity - old_qty, reference="تعديل يدوي"))
        db.commit()
    db.refresh(p)
    return p_dict(p)

@router.delete("/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")
    p.is_active = False
    db.commit()
    return {"message": "تم حذف المنتج"}

# ── Image upload ───────────────────────────────────────────────────────────────
@router.post("/products/{product_id}/image")
def upload_image(product_id: int, data: ImageUpload, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")

    img = data.image_data
    if not img.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="يجب أن تكون الصورة بتنسيق base64 data URI")

    # Rough size check — base64 string of 2MB image ≈ 2.7M chars
    if len(img) > 3_000_000:
        raise HTTPException(status_code=400, detail="الصورة كبيرة جداً — الحد الأقصى 2 ميجابايت")

    p.image_data = img
    db.commit()
    return {"success": True, "message": "تم حفظ الصورة"}

@router.delete("/products/{product_id}/image")
def delete_image(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")
    p.image_data = None
    db.commit()
    return {"success": True, "message": "تم حذف الصورة"}

# ── Stock ──────────────────────────────────────────────────────────────────────
@router.post("/stock-adjust")
def adjust_stock(data: StockAdjust, db: Session = Depends(get_db)):
    p = db.query(Product).filter_by(id=data.product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="المنتج غير موجود")
    if data.move_type == "صادر" and p.quantity < data.quantity:
        raise HTTPException(status_code=400, detail="الكمية غير كافية")
    if data.move_type == "وارد":    p.quantity += data.quantity
    elif data.move_type == "صادر": p.quantity -= data.quantity
    else:                           p.quantity  = data.quantity
    db.add(StockMovement(product_id=p.id, move_type=data.move_type,
                         quantity=data.quantity, notes=data.notes))
    db.commit()
    return p_dict(p)

@router.get("/stock-movements")
def get_movements(product_id: Optional[int] = None, db: Session = Depends(get_db)):
    q = db.query(StockMovement)
    if product_id:
        q = q.filter_by(product_id=product_id)
    moves = q.order_by(StockMovement.created_at.desc()).limit(300).all()
    return [{
        "id": m.id,
        "product_name": m.product.name if m.product else "",
        "move_type": m.move_type, "quantity": m.quantity,
        "reference": m.reference, "notes": m.notes,
        "created_at": m.created_at.strftime("%Y-%m-%d %H:%M")
    } for m in moves]

@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name} for c in db.query(Category).all()]

@router.post("/categories")
def create_category(name: str, db: Session = Depends(get_db)):
    if db.query(Category).filter_by(name=name).first():
        raise HTTPException(status_code=400, detail="الفئة موجودة")
    c = Category(name=name)
    db.add(c); db.commit(); db.refresh(c)
    return {"id": c.id, "name": c.name}

@router.post("/bulk-import")
def bulk_import(data: dict, db: Session = Depends(get_db)):
    rows = data.get("products", [])
    if not rows:
        raise HTTPException(status_code=400, detail="لا توجد بيانات")
    created = updated = 0; errors = []
    for i, row in enumerate(rows):
        try:
            name    = str(row.get("name","")).strip()
            if not name: errors.append(f"صف {i+1}: اسم مطلوب"); continue
            barcode = str(row.get("barcode","")).strip() or None
            sku     = str(row.get("sku","")).strip() or None
            cat_name= str(row.get("category","")).strip()
            unit    = str(row.get("unit","قطعة")).strip() or "قطعة"
            cost    = float(row.get("cost_price",0) or 0)
            price   = float(row.get("selling_price",0) or 0)
            qty     = float(row.get("quantity",0) or 0)
            thresh  = float(row.get("low_stock_threshold",5) or 5)
            cat_obj = None
            if cat_name:
                cat_obj = db.query(Category).filter_by(name=cat_name).first()
                if not cat_obj:
                    cat_obj = Category(name=cat_name); db.add(cat_obj); db.flush()
            existing = None
            if barcode: existing = db.query(Product).filter_by(barcode=barcode).first()
            if not existing and sku: existing = db.query(Product).filter_by(sku=sku).first()
            if existing:
                existing.name=name; existing.cost_price=cost; existing.selling_price=price
                existing.unit=unit; existing.low_stock_threshold=thresh
                if cat_obj: existing.category_id=cat_obj.id
                if qty > 0 and qty != existing.quantity:
                    diff = qty - existing.quantity; existing.quantity = qty
                    db.add(StockMovement(product_id=existing.id, move_type="تعديل",
                                        quantity=diff, reference="استيراد مجمع"))
                updated += 1
            else:
                p = Product(name=name, barcode=barcode, sku=sku, cost_price=cost,
                            selling_price=price, quantity=qty, unit=unit,
                            low_stock_threshold=thresh,
                            category_id=cat_obj.id if cat_obj else None)
                db.add(p); db.flush()
                if qty > 0:
                    db.add(StockMovement(product_id=p.id, move_type="وارد",
                                        quantity=qty, reference="استيراد مجمع"))
                created += 1
        except Exception as e:
            errors.append(f"صف {i+1}: {str(e)}")
    db.commit()
    return {"created": created, "updated": updated, "errors": errors,
            "message": f"تم استيراد {created} جديد، تحديث {updated}"}
