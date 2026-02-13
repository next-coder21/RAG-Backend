import os
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pyngrok import ngrok, conf
from dotenv import load_dotenv
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Load environment variables from .env file
load_dotenv()

# --- IMPORT MODULAR COMPONENTS ---
from src.rag.core import RAGCore
from src.rag.engine import StorageEngine
from src.rag.generator import Generator
import src.database.schema as schema_db
import src.api.dependencies as dep
from src.api.routers import main_router
from src.api.limiter import limiter

# ------------------ CONFIG & PATHS ------------------
BASE_DIR = os.getcwd()
CLIENT_STORAGE_DIR = os.path.join(BASE_DIR, "client_storage")
# Use environment variable for model path, otherwise use local path
DEFAULT_MODEL_PATH = os.path.join(BASE_DIR, "models", "mistral-7b-instruct-v0.2.Q4_K_M.gguf")
LLM_PATH = os.getenv("LLM_MODEL_PATH", DEFAULT_MODEL_PATH)

# Use environment variable for port, default to 8000 for RunPod compatibility
APP_PORT = int(os.getenv("PORT", 8000))

# ------------------ SYSTEM INITIALIZATION ------------------
print("\n🚀 STARTING HTI MULTI-TENANT ENGINE...")

# 1. Initialize Database Tables & Admin
schema_db.init_db()

# 2. Initialize RAG Core (Loads Models - Heavy Lift)
print("🔹 Initializing AI Core...")
# CHANGED: Switched to Nomic v1.5 to support Tables, OCR, and 8k Context
core_system = RAGCore(
    llm_path=LLM_PATH, 
    base_storage_path=CLIENT_STORAGE_DIR,
    embed_model="nomic-ai/nomic-embed-text-v1.5"
    # embed_model="BAAI/bge-small-en-v1.5"
)

# 3. Initialize RAG Sub-Systems
storage_engine = StorageEngine(core_system)
generator = Generator(core_system, storage_engine)

# 4. DEPENDENCY INJECTION
# We inject the initialized objects into the dependencies module
# so 'routes.py' can use them without circular imports.
dep.rag_core = core_system
dep.rag_storage = storage_engine
dep.rag_generator = generator

# ------------------ FASTAPI APP SETUP ------------------
app = FastAPI(title="Multi-Tenant RAG API", version="3.0")

# --- GLOBAL ERROR HANDLING ---
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": str(exc.detail), "code": exc.status_code}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    msg = f"Validation Error: {errors[0]['msg']} at {errors[0]['loc']}" if errors else "Validation Error"
    return JSONResponse(
        status_code=422,
        content={"error": msg, "code": 422, "details": errors}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    print(f"🔥 UNHANDLED ERROR: {exc}")
    import traceback
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"error": "An internal server error occurred. Our team has been notified.", "code": 500}
    )

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

import src.database.actions as db_actions

@app.middleware("http")
async def maintenance_middleware(request: Request, call_next):
    # Bypass for health check and OPTIONS requests
    # 1. Always allow OPTIONS for CORS (let CORSMiddleware handle it)
    if request.method == "OPTIONS":
        return await call_next(request)

    # 2. Check path. We only care about /api/ paths
    if request.url.path.startswith("/api/"):
        is_manual = db_actions.get_system_setting("maintenance_mode", False)
        start_at = db_actions.get_system_setting("maintenance_start_at")
        end_at = db_actions.get_system_setting("maintenance_end_at")
        
        is_maintenance = is_manual
        
        from datetime import datetime
        now = datetime.now().isoformat()

        # 1. Start maintenance based on schedule if not already manual
        if not is_maintenance and start_at:
            if end_at:
                is_maintenance = start_at <= now <= end_at
            else:
                is_maintenance = now >= start_at
        
        # 2. CRITICAL: If we have an end time and we are PAST it, force maintenance OFF
        # This handles the "auto-off" requirement even if the manual toggle is still ON
        if is_maintenance and end_at and now > end_at:
            is_maintenance = False
            # Automatically deactivate the manual toggle in DB if it was on
            if is_manual:
                db_actions.update_system_setting("maintenance_mode", False)

        if is_maintenance:
            # 1. Allow health check to return 503 with detailed data
            if request.url.path == "/api/health":
                content = {
                    "status": "maintenance",
                    "maintenance_mode": True,
                    "maintenance_start_at": start_at,
                    "maintenance_end_at": end_at,
                    "maintenance_name": db_actions.get_system_setting("maintenance_name"),
                    "maintenance_id": db_actions.get_system_setting("maintenance_id"),
                    "maintenance_version": db_actions.get_system_setting("maintenance_version"),
                    "maintenance_core_version": db_actions.get_system_setting("maintenance_core_version"),
                }
                return JSONResponse(status_code=503, content=content, headers={"X-Maintenance-Mode": "1"})

            # 2. Path-based Bypasses (Essential services)
            bypass_prefixes = [
                "/api/login", 
                "/api/super-admin/login",
                "/api/refresh", 
                "/api/logout",
                "/api/admin",
                "/api/auth"
            ]
            
            if any(request.url.path.startswith(p) for p in bypass_prefixes):
                return await call_next(request)

            # 3. --- ADMIN BYPASS ---
            # If the user is an administrator, allow them to use all APIs during maintenance
            user_id = dep.get_optional_user_id(request)
            if user_id:
                context = db_actions.get_user_auth_context(user_id)
                if context and context.get("role") in ["superadmin", "client-admin", "admin"]:
                    return await call_next(request)

            # 4. Block general traffic
            return JSONResponse(
                status_code=503,
                content={
                    "error": "System Under Maintenance", 
                    "message": "HTI Engine is currently undergoing scheduled updates. Support for normal API traffic is paused.", 
                    "code": 503
                }
            )
    
    response = await call_next(request)
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4200",
        "http://127.0.0.1:4200",
        "http://127.0.0.1:5500",
        "http://192.168.1.64:4200",
        "http://122.165.123.168:4200", # Public IP Access
        "https://hti-project-ui.web.app", 
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register the Routes
app.include_router(main_router)

# --- SERVE LOGOS ---
# Mount the client_storage folder to serve branding logos
# Usage: /api/logos/{client_id}/branding/{filename}
app.mount("/api/logos", StaticFiles(directory=CLIENT_STORAGE_DIR), name="logos")

# ------------------ MAIN EXECUTION ------------------
if __name__ == "__main__":
    # NGROK_TOKEN = "34jIlKXxKe55MT095Y4KDyI7NeZ_5hya5uMsp5ehbhZAxrsGe" 
    NGROK_TOKEN = ""
    if NGROK_TOKEN:
        try:
            conf.get_default().auth_token = NGROK_TOKEN
            # Open a tunnel to port
            tunnel = ngrok.connect(APP_PORT)
            print("🔗 Ngrok Tunnel:", tunnel.public_url)
        except Exception as e:
            print(f"Ngrok Warning: {e}")

    uvicorn.run(app, host="0.0.0.0", port=APP_PORT)