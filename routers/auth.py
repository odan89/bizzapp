# -*- coding: utf-8 -*-
"""routers/auth.py — Role-based auth with per-user customizable permissions"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import hashlib, os, json, secrets, sys

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ── Session store ─────────────────────────────────────────────────────────────
SESSIONS: dict = {}

# ── File paths ────────────────────────────────────────────────────────────────
if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(sys.executable)
else:
    _APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

USERS_FILE       = os.path.join(_APP_DIR, "users.json")
PERMISSIONS_FILE = os.path.join(_APP_DIR, "permissions.json")

# ── All pages/features that can be toggled ─────────────────────────────────────
# Each entry: { id, label, api_prefixes, category }
ALL_PAGES = [
    # Sales
    {"id": "pos",            "label": "نقطة البيع",         "api": ["/api/sales"],                     "cat": "المبيعات"},
    {"id": "sales_list",     "label": "سجل المبيعات",       "api": ["/api/sales"],                     "cat": "المبيعات"},
    {"id": "shifts",         "label": "الوردية",             "api": ["/api/shifts"],                    "cat": "المبيعات"},
    # Customers
    {"id": "customers",      "label": "إدارة العملاء",      "api": ["/api/customers"],                 "cat": "العملاء"},
    {"id": "debts",          "label": "الديون والآجل",       "api": ["/api/customers/debt"],            "cat": "العملاء"},
    # Inventory
    {"id": "inventory",      "label": "المنتجات",            "api": ["/api/inventory/products"],        "cat": "المخزون"},
    {"id": "stock_movements","label": "حركة المخزون",        "api": ["/api/inventory/stock"],           "cat": "المخزون"},
    # Finance
    {"id": "expenses",       "label": "المصروفات",           "api": ["/api/accounting"],                "cat": "المالية"},
    {"id": "profit_loss",    "label": "الأرباح والخسائر",    "api": ["/api/accounting", "/api/reports"],"cat": "المالية"},
    {"id": "suppliers",      "label": "الموردون",            "api": ["/api/suppliers"],                 "cat": "المالية"},
    # Reports
    {"id": "reports",        "label": "التقارير",            "api": ["/api/reports"],                   "cat": "التقارير"},
    # Admin
    {"id": "users",          "label": "إدارة المستخدمين",   "api": ["/api/auth/users", "/api/auth/create-user", "/api/auth/edit-user", "/api/auth/delete-user"], "cat": "الإدارة"},
    {"id": "settings",       "label": "الإعدادات",           "api": ["/api/settings"],                  "cat": "الإدارة"},
]

# ── Default role templates ────────────────────────────────────────────────────
ROLE_DEFAULTS = {
    "admin": {
        "label": "مدير",
        "color": "#ef4444",
        "pages": [p["id"] for p in ALL_PAGES]   # everything
    },
    "sales": {
        "label": "مبيعات",
        "color": "#3b82f6",
        "pages": ["pos", "sales_list", "shifts", "customers", "inventory"]
    },
    "accounting": {
        "label": "محاسب",
        "color": "#10b981",
        "pages": ["sales_list", "customers", "debts", "expenses", "profit_loss", "suppliers", "reports"]
    },
    "user": {
        "label": "موظف",
        "color": "#8b5cf6",
        "pages": ["pos", "sales_list", "inventory"]
    }
}

# ── Default users ─────────────────────────────────────────────────────────────
DEFAULT_USERS = {
    "admin": {
        "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
        "role": "admin",
        "display_name": "المدير",
        "pages": None   # None = use role defaults
    },
    "sales": {
        "password_hash": hashlib.sha256("sales123".encode()).hexdigest(),
        "role": "sales",
        "display_name": "موظف المبيعات",
        "pages": None
    },
    "accounting": {
        "password_hash": hashlib.sha256("accounting123".encode()).hexdigest(),
        "role": "accounting",
        "display_name": "المحاسب",
        "pages": None
    }
}

# ── Helpers ───────────────────────────────────────────────────────────────────
def load_users() -> dict:
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_USERS.copy()

def save_users(users: dict):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def get_user_pages(user: dict) -> List[str]:
    """Get the effective page list for a user (custom or role default)."""
    if user.get("pages") is not None:
        return user["pages"]
    role = user.get("role", "user")
    return ROLE_DEFAULTS.get(role, ROLE_DEFAULTS["user"])["pages"]

def get_session(request: Request) -> dict | None:
    token = request.cookies.get("session_token")
    if not token:
        return None
    return SESSIONS.get(token)

def is_admin(request: Request) -> bool:
    s = get_session(request)
    return s is not None and s.get("role") == "admin"

def is_route_allowed(path: str, role: str, allowed_pages: List[str]) -> bool:
    """Check if a path is allowed based on the user's permitted pages."""
    if role == "admin":
        return True
    # Find which pages give access to this path
    for page in ALL_PAGES:
        if page["id"] in allowed_pages:
            for api_prefix in page["api"]:
                if path.startswith(api_prefix):
                    return True
    # Always allow: auth, license, settings GET, health
    always = ["/api/auth", "/api/license", "/api/health"]
    for a in always:
        if path.startswith(a):
            return True
    return False

# ── Models ────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str

class ChangePasswordRequest(BaseModel):
    username: str
    old_password: str
    new_password: str

class CreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: str
    role: str
    pages: Optional[List[str]] = None  # None = use role defaults

class EditUserRequest(BaseModel):
    username: str
    new_username: str
    display_name: str
    role: str
    new_password: str = ""
    pages: Optional[List[str]] = None  # None = use role defaults

class DeleteUserRequest(BaseModel):
    username: str

class UpdatePermissionsRequest(BaseModel):
    username: str
    pages: List[str]   # list of page IDs to allow

# ── Login / Logout / Me ───────────────────────────────────────────────────────
@router.post("/login")
def login(req: LoginRequest):
    users = load_users()
    user = users.get(req.username.lower())
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "message": "اسم المستخدم غير صحيح"})
    if user["password_hash"] != hash_password(req.password):
        return JSONResponse(status_code=401, content={"success": False, "message": "كلمة المرور غير صحيحة"})

    pages = get_user_pages(user)
    token = secrets.token_hex(32)
    SESSIONS[token] = {
        "username": req.username.lower(),
        "role": user["role"],
        "display_name": user.get("display_name", req.username),
        "pages": pages
    }
    response = JSONResponse(content={
        "success": True,
        "username": req.username.lower(),
        "role": user["role"],
        "display_name": user.get("display_name", req.username),
        "pages": pages
    })
    response.set_cookie(key="session_token", value=token, httponly=True, samesite="lax", max_age=86400 * 7)
    return response

@router.post("/logout")
def logout(request: Request):
    token = request.cookies.get("session_token")
    if token and token in SESSIONS:
        del SESSIONS[token]
    r = JSONResponse(content={"success": True})
    r.delete_cookie("session_token")
    return r

@router.get("/me")
def get_me(request: Request):
    s = get_session(request)
    if not s:
        return JSONResponse(status_code=401, content={"authenticated": False})
    return {"authenticated": True, **s}

@router.post("/change-password")
def change_password(req: ChangePasswordRequest, request: Request):
    session = get_session(request)
    if not session:
        return JSONResponse(status_code=401, content={"success": False, "message": "غير مصرح"})
    if session["role"] != "admin" and session["username"] != req.username.lower():
        return JSONResponse(status_code=403, content={"success": False, "message": "غير مصرح"})
    users = load_users()
    user = users.get(req.username.lower())
    if not user:
        return JSONResponse(status_code=404, content={"success": False, "message": "المستخدم غير موجود"})
    if session["username"] == req.username.lower():
        if user["password_hash"] != hash_password(req.old_password):
            return JSONResponse(status_code=400, content={"success": False, "message": "كلمة المرور الحالية غير صحيحة"})
    if len(req.new_password) < 4:
        return JSONResponse(status_code=400, content={"success": False, "message": "كلمة المرور 4 أحرف على الأقل"})
    users[req.username.lower()]["password_hash"] = hash_password(req.new_password)
    save_users(users)
    return {"success": True, "message": "تم تغيير كلمة المرور"}

# ── User management (admin only) ──────────────────────────────────────────────
@router.get("/users")
def list_users(request: Request):
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"detail": "للمدير فقط"})
    users = load_users()
    return [
        {
            "username": k,
            "role": v["role"],
            "display_name": v.get("display_name", k),
            "pages": get_user_pages(v),
            "using_role_defaults": v.get("pages") is None
        }
        for k, v in users.items()
    ]

@router.get("/pages")
def get_all_pages(request: Request):
    """Return the full page/permission catalog."""
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"detail": "للمدير فقط"})
    return {
        "pages": ALL_PAGES,
        "role_defaults": ROLE_DEFAULTS
    }

@router.post("/create-user")
def create_user(req: CreateUserRequest, request: Request):
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"success": False, "message": "للمدير فقط"})
    username = req.username.strip().lower()
    if not username:
        return JSONResponse(status_code=400, content={"success": False, "message": "اسم المستخدم مطلوب"})
    if len(req.password) < 4:
        return JSONResponse(status_code=400, content={"success": False, "message": "كلمة المرور 4 أحرف على الأقل"})
    if req.role not in ROLE_DEFAULTS:
        return JSONResponse(status_code=400, content={"success": False, "message": f"الدور غير صحيح. الأدوار المتاحة: {list(ROLE_DEFAULTS.keys())}"})
    users = load_users()
    if username in users:
        return JSONResponse(status_code=400, content={"success": False, "message": "اسم المستخدم موجود مسبقاً"})
    users[username] = {
        "password_hash": hash_password(req.password),
        "role": req.role,
        "display_name": req.display_name.strip() or username,
        "pages": req.pages  # None = use role defaults
    }
    save_users(users)
    return {"success": True, "message": f"تم إنشاء المستخدم {username}"}

@router.post("/edit-user")
def edit_user(req: EditUserRequest, request: Request):
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"success": False, "message": "للمدير فقط"})
    username = req.username.strip().lower()
    new_username = req.new_username.strip().lower()
    if not new_username:
        return JSONResponse(status_code=400, content={"success": False, "message": "اسم المستخدم مطلوب"})
    if req.role not in ROLE_DEFAULTS:
        return JSONResponse(status_code=400, content={"success": False, "message": "الدور غير صحيح"})
    users = load_users()
    if username not in users:
        return JSONResponse(status_code=404, content={"success": False, "message": "المستخدم غير موجود"})
    if new_username != username and new_username in users:
        return JSONResponse(status_code=400, content={"success": False, "message": "اسم المستخدم الجديد موجود مسبقاً"})
    # Prevent removing last admin
    if users[username]["role"] == "admin" and req.role != "admin":
        if sum(1 for u in users.values() if u["role"] == "admin") <= 1:
            return JSONResponse(status_code=400, content={"success": False, "message": "يجب أن يبقى مدير واحد على الأقل"})
    updated = {
        "password_hash": users[username]["password_hash"],
        "role": req.role,
        "display_name": req.display_name.strip() or new_username,
        "pages": req.pages
    }
    if req.new_password and len(req.new_password) >= 4:
        updated["password_hash"] = hash_password(req.new_password)
    elif req.new_password:
        return JSONResponse(status_code=400, content={"success": False, "message": "كلمة المرور 4 أحرف على الأقل"})
    del users[username]
    users[new_username] = updated
    # Update live sessions
    pages = get_user_pages(updated)
    for sess in SESSIONS.values():
        if sess["username"] == username:
            sess["username"] = new_username
            sess["role"] = req.role
            sess["display_name"] = updated["display_name"]
            sess["pages"] = pages
    save_users(users)
    return {"success": True, "message": "تم تعديل المستخدم"}

@router.post("/update-permissions")
def update_permissions(req: UpdatePermissionsRequest, request: Request):
    """Admin sets exactly which pages a specific user can access."""
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"success": False, "message": "للمدير فقط"})
    users = load_users()
    username = req.username.strip().lower()
    if username not in users:
        return JSONResponse(status_code=404, content={"success": False, "message": "المستخدم غير موجود"})
    # Validate page IDs
    valid_ids = {p["id"] for p in ALL_PAGES}
    invalid = [p for p in req.pages if p not in valid_ids]
    if invalid:
        return JSONResponse(status_code=400, content={"success": False, "message": f"صفحات غير صحيحة: {invalid}"})
    users[username]["pages"] = req.pages
    # Update live session immediately
    for sess in SESSIONS.values():
        if sess["username"] == username:
            sess["pages"] = req.pages
    save_users(users)
    return {"success": True, "message": "تم تحديث الصلاحيات"}

@router.post("/reset-permissions")
def reset_permissions(req: DeleteUserRequest, request: Request):
    """Reset user permissions back to their role defaults."""
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"success": False, "message": "للمدير فقط"})
    users = load_users()
    username = req.username.strip().lower()
    if username not in users:
        return JSONResponse(status_code=404, content={"success": False, "message": "المستخدم غير موجود"})
    users[username]["pages"] = None  # None = use role defaults
    role = users[username]["role"]
    pages = ROLE_DEFAULTS.get(role, ROLE_DEFAULTS["user"])["pages"]
    for sess in SESSIONS.values():
        if sess["username"] == username:
            sess["pages"] = pages
    save_users(users)
    return {"success": True, "message": "تمت إعادة الضبط للإعدادات الافتراضية"}

@router.post("/delete-user")
def delete_user(req: DeleteUserRequest, request: Request):
    if not is_admin(request):
        return JSONResponse(status_code=403, content={"success": False, "message": "للمدير فقط"})
    session = get_session(request)
    username = req.username.strip().lower()
    if username == session["username"]:
        return JSONResponse(status_code=400, content={"success": False, "message": "لا يمكنك حذف حسابك الخاص"})
    users = load_users()
    if username not in users:
        return JSONResponse(status_code=404, content={"success": False, "message": "المستخدم غير موجود"})
    if users[username]["role"] == "admin":
        if sum(1 for u in users.values() if u["role"] == "admin") <= 1:
            return JSONResponse(status_code=400, content={"success": False, "message": "لا يمكن حذف المدير الوحيد"})
    del users[username]
    to_remove = [t for t, s in SESSIONS.items() if s["username"] == username]
    for t in to_remove:
        del SESSIONS[t]
    save_users(users)
    return {"success": True, "message": f"تم حذف المستخدم {username}"}
