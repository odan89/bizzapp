"""routers/license_router.py — License check and activation endpoints"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from license import get_machine_id, validate_key, save_license, is_licensed

router = APIRouter(prefix="/api/license", tags=["license"])


class ActivateRequest(BaseModel):
    key: str
    machine_id: str = ""   # client sends back what it displayed


@router.get("/status")
def license_status():
    licensed = is_licensed()
    machine_id = get_machine_id()
    return {
        "licensed": licensed,
        "machine_id": machine_id,
    }


@router.post("/activate")
def activate(req: ActivateRequest):
    # Validate against the machine_id the UI showed the user (most reliable)
    # Fall back to server-side detection if not provided
    mid = req.machine_id.strip() if req.machine_id.strip() else get_machine_id()
    if validate_key(req.key, mid):
        save_license(req.key, mid)
        return {"success": True, "message": "تم تفعيل التطبيق بنجاح! ✅"}
    return JSONResponse(
        status_code=400,
        content={"success": False, "message": "مفتاح التفعيل غير صحيح. تأكد من الرقم وأعد المحاولة."}
    )
