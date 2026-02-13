import os
import jwt
import threading
import queue
from typing import Optional
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

# Import Database Actions for Auth checks
import src.database.actions as db

# ==========================
# CONFIG & GLOBALS
# ==========================
# Load SECRET_KEY from environment for security
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "hti_engine_fallback_dev_key_DO_NOT_USE_IN_PRODUCTION")
security = HTTPBearer()

# Concurrency Control
processing_lock = threading.Lock()
wait_queue = queue.Queue()
MAX_WAITING_USERS = 5

# RAG Objects Placeholders (Injected from app.py)
rag_core = None
rag_storage = None
rag_generator = None

# ==========================
# PYDANTIC MODELS
# ==========================
class LoginRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: str

class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    role_id: Optional[str] = None
    client_id: Optional[str] = None 

class SessionCreate(BaseModel):
    title: str = "New Conversation"

class QueryRequest(BaseModel):
    query: str
    session_id: str
    mode: str = "normal"

# --- NEW: Stateless Request for Public API ---
class PublicQueryRequest(BaseModel):
    query: str
    mode: Optional[str] = "normal"
    # No session_id required

class CreateClientRequest(BaseModel):
    name: str
    domain_prefix: str
    contact_name: str
    contact_phone: Optional[str] = None
    max_users: int
    storage_limit_gb: int
    plan_tier: str
    admin_email: str
    admin_password: str
    logo: Optional[str] = None
    interface_density: Optional[str] = "spacious"

class StatusUpdateRequest(BaseModel):
    is_active: bool

class ApiKeyRequest(BaseModel):
    name: str
    client_id: Optional[str] = None
    department_id: Optional[str] = None

class UserUpdateRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    role_id: Optional[str] = None
    password: Optional[str] = None
    is_active: Optional[bool] = None

class ClientUpdateRequest(BaseModel):
    name: Optional[str] = None
    domain_prefix: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    max_users: Optional[int] = None
    storage_limit_gb: Optional[int] = None
    plan_tier: Optional[str] = None
    is_active: Optional[bool] = None
    logo: Optional[str] = None
    admin_email: Optional[str] = None
    admin_password: Optional[str] = None
    interface_density: Optional[str] = None

# ==========================
# AUTH HELPERS
# ==========================

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload["user_id"]

        # Validate Session & Role
        valid, role_or_error = db.check_user_session_valid(user_id)
        if not valid:
            raise HTTPException(status_code=401, detail=role_or_error)

        db.update_user_activity(user_id)
        
        # Fetch full context (permissions, etc.)
        context = db.get_user_auth_context(user_id)
        if context:
            return {"id": user_id, "role": role_or_error, "permissions": context.get("permissions", []), "client_id": context.get("client_id")}
        
        return {"id": user_id, "role": role_or_error, "permissions": [], "client_id": None}

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid auth token")

def get_optional_user_id(request: Request) -> Optional[str]:
    auth_header = request.headers.get('Authorization')
    if auth_header and auth_header.startswith("Bearer "):
        try:
            token = auth_header.split(" ")[1]
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            return payload.get("user_id")
        except:
            return None
    return None

def verify_admin_access(current_user: dict, target_user_id: str, required_permission: Optional[str] = None):
    """
    Ensures that an admin can only modify users within their own organization.
    Superadmins can modify anyone.
    If required_permission is set, it checks that instead of just role.
    """
    role = current_user["role"]
    requester_id = current_user["id"]
    perms = current_user.get("permissions", [])

    if role == "superadmin":
        return True

    # 1. Check Permissions or Role
    has_permission = False
    if role in ["client-admin", "admin"]:
        has_permission = True
    elif required_permission:
        if required_permission in perms or "*" in perms:
            has_permission = True
    
    if not has_permission:
         raise HTTPException(403, "Insufficient permissions")

    # 2. Check Scoping (Cross-Organization Access)
    # Even if you have permission, it must be for your own client (unless superadmin)
    try:
        # Use client_id from current_user if available (it should be)
        requester_client_id = current_user.get("client_id")
        if not requester_client_id:
             requester_client_id = db.get_client_id_by_user(requester_id)

        target_client_id = db.get_client_id_by_user(target_user_id)
        
        if requester_client_id and target_client_id and requester_client_id == target_client_id:
            return True
    except Exception:
        pass
    
    raise HTTPException(403, "Cross-organization access denied")

class RequireRole:
    def __init__(self, allowed_roles: list):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user: dict = Depends(get_current_user)):
        # Superadmin bypass
        if current_user["role"] == "superadmin": return current_user
        
        if current_user["role"] not in self.allowed_roles:
            raise HTTPException(status_code=403, detail=f"Insufficient permissions. Required: {self.allowed_roles}")
        return current_user

class RequirePermission:
    """
    Granular Permission Dependency.
    Checks if user has a specific permission string (e.g. 'user_create', 'file_delete').
    """
    def __init__(self, permission: str):
        self.permission = permission

    def __call__(self, current_user: dict = Depends(get_current_user)):
        perms = current_user.get("permissions", [])
        
        # 1. Superadmin has all permissions implicitly
        if current_user["role"] == "superadmin": return current_user
        
        # 2. Check for Wildcard or Explicit Permission
        if "*" in perms or self.permission in perms:
            return current_user
            
        raise HTTPException(status_code=403, detail=f"Action forbidden. Missing permission: {self.permission}")