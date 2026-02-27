"""main.py — Business Manager v2"""
import os, sys, threading, time, webbrowser, traceback
from contextlib import asynccontextmanager
import uvicorn
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

if getattr(sys,'frozen',False): BASE_DIR = sys._MEIPASS
else: BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR,"templates")
STATIC_DIR    = os.path.join(BASE_DIR,"static")
sys.path.insert(0, BASE_DIR)

from database import init_db
from routers import inventory, sales, accounting, reports, settings as settings_router
from routers.license_router import router as license_router
from routers.auth      import router as auth_router, get_session, is_route_allowed, ALL_PAGES
from routers.customers import router as customers_router
from routers.suppliers import router as suppliers_router
from routers.shifts    import router as shifts_router
from license import is_licensed

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="Business Manager",
    version="2.0.0",
    lifespan=lifespan,
    redirect_slashes=False
)

# Global exception handler — ALWAYS return JSON, never HTML
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc.detail)})

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc):
    return JSONResponse(status_code=422, content={"detail": str(exc)})

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc):
    import traceback
    return JSONResponse(status_code=500, content={"detail": str(exc), "trace": traceback.format_exc()[-500:]})

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(license_router)
app.include_router(auth_router)

@app.middleware("http")
async def security_middleware(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api"):
        return await call_next(request)
    if path.startswith("/api/license") or path.startswith("/api/auth"):
        return await call_next(request)
    if not is_licensed():
        return JSONResponse(status_code=403, content={"detail":"App not licensed"})
    session = get_session(request)
    if not session:
        return JSONResponse(status_code=401, content={"detail":"Login required","redirect":"login"})
    allowed_pages = session.get("pages", [])
    if not is_route_allowed(path, session["role"], allowed_pages):
        return JSONResponse(status_code=403, content={"detail": "Access denied - insufficient permissions"})
    if session["role"] != "admin" and path.startswith("/api/settings") and request.method != "GET":
        return JSONResponse(status_code=403, content={"detail": "Admin only"})
    return await call_next(request)

# Health check — always JSON  
@app.get("/api/health")
def health():
    routes = [{"path": str(r.path), "methods": list(r.methods)} 
              for r in app.routes if hasattr(r, 'methods')]
    cust_routes = [r for r in routes if 'customers' in r['path']]
    return {"status": "ok", "version": "2.0", "customer_routes": cust_routes, "total_routes": len(routes)}

app.include_router(inventory.router)
app.include_router(sales.router)
app.include_router(accounting.router)
app.include_router(reports.router)
app.include_router(settings_router.router)
app.include_router(customers_router)
app.include_router(suppliers_router)
app.include_router(shifts_router)

# SPA catch-all — NEVER serve HTML for /api routes
@app.get("/")
@app.get("/{path:path}")
def serve_spa(path: str = ""):
    # Log to console for debugging
    print(f"[SPA] path='{path}'", flush=True)
    # Block ALL /api/* paths — return JSON 404, never HTML
    if "api" in path.lower().split("/")[0]:
        print(f"[SPA] BLOCKING api path: {path}", flush=True)
        return JSONResponse(
            status_code=404,
            content={"detail": f"API route not found: /{path}"}
        )
    index_file = os.path.join(TEMPLATES_DIR, "index.html")
    if not os.path.exists(index_file):
        return JSONResponse(status_code=500, content={"detail": "index.html not found"})
    return FileResponse(index_file)

PORT = 8765
def open_browser():
    time.sleep(2)
    webbrowser.open(f"http://127.0.0.1:{PORT}")

def main():
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")

if __name__ == "__main__":
    main()
