"""routers/settings.py — Business settings and backup"""

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import shutil, os, sys, datetime
from database import get_db, BusinessSettings

router = APIRouter(prefix="/api/settings", tags=["settings"])


def get_app_dir() -> str:
    """
    Returns the directory where runtime data (business.db, users.json, reports/)
    should live. Works correctly both as a plain Python script and as a
    PyInstaller-frozen EXE.

    - Frozen EXE  → folder that contains the .exe  (sys.executable's parent)
    - Plain script → folder that contains main.py   (two levels up from this file)
    """
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller EXE — data lives next to the .exe
        return os.path.dirname(sys.executable)
    else:
        # Running as script — data lives in the project root
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SettingsUpdate(BaseModel):
    business_name: Optional[str] = None
    owner_name: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    tax_rate: Optional[float] = None
    currency: Optional[str] = None
    invoice_footer: Optional[str] = None
    pin_code: Optional[str] = None


@router.get("/")
def get_settings(db: Session = Depends(get_db)):
    s = db.query(BusinessSettings).first()
    if not s:
        s = BusinessSettings()
        db.add(s)
        db.commit()
        db.refresh(s)
    return {
        "business_name": s.business_name,
        "owner_name":    s.owner_name,
        "address":       s.address,
        "phone":         s.phone,
        "tax_rate":      s.tax_rate,
        "currency":      s.currency,
        "invoice_footer":s.invoice_footer,
        "has_pin":       bool(s.pin_code),
    }


@router.put("/")
def update_settings(data: SettingsUpdate, db: Session = Depends(get_db)):
    s = db.query(BusinessSettings).first()
    if not s:
        s = BusinessSettings()
        db.add(s)
    for k, v in data.dict().items():
        if v is not None:
            setattr(s, k, v)
    db.commit()
    return {"message": "تم حفظ الإعدادات بنجاح"}


@router.get("/backup")
def backup_database():
    app_dir  = get_app_dir()
    db_path  = os.path.join(app_dir, "business.db")

    if not os.path.exists(db_path):
        # Show helpful debug info
        return {
            "error": "ملف قاعدة البيانات غير موجود",
            "looked_in": db_path,
            "app_dir": app_dir,
            "files_found": os.listdir(app_dir) if os.path.exists(app_dir) else []
        }

    # Save backup next to the EXE in a Backups/ subfolder
    backup_dir = os.path.join(app_dir, "Backups")
    os.makedirs(backup_dir, exist_ok=True)

    timestamp   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"backup_{timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_name)

    shutil.copy2(db_path, backup_path)

    return FileResponse(
        backup_path,
        media_type="application/octet-stream",
        filename=backup_name
    )
