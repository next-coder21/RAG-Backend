import string
import secrets
import time
import psutil
from typing import Optional, List, Dict
from fastapi import APIRouter, Depends, HTTPException, Request

import src.database.actions as db
import src.api.dependencies as dep
from src.api.limiter import limiter

router = APIRouter()

# =========================================================
# CLIENTS (SuperAdmin)
# =========================================================

@router.get("/api/admin/clients", dependencies=[Depends(dep.RequireRole(["superadmin"]))])
async def admin_get_clients(current_user: dict = Depends(dep.get_current_user)):
    return db.get_all_clients_with_counts()

@router.post("/api/admin/clients", dependencies=[Depends(dep.RequireRole(["superadmin"]))])
async def create_client_endpoint(req: dep.CreateClientRequest, request: Request, current_user: dict = Depends(dep.get_current_user)):
    result = db.create_client_with_admin(
        name=req.name,
        admin_email=req.admin_email,
        admin_password=req.admin_password,
        max_users=req.max_users,
        storage_limit_gb=req.storage_limit_gb,
        domain_prefix=req.domain_prefix,
        contact_name=req.contact_name,
        contact_phone=req.contact_phone,
        plan_tier=req.plan_tier,
        logo=req.logo
    )
    
    if result["success"]:
        client_id = result["client_id"]
        try:
            dep.rag_storage.provision_client(client_id)
        except Exception as e:
            print(f"⚠️ Storage provision warning: {e}")
    else:
        raise HTTPException(400, detail=result.get("error"))
        
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], client_id, "CLIENT_CREATED", "client", client_id, details={"name": req.name}, ip_address=ip)
    return result

@router.patch("/api/admin/clients/{client_id}", dependencies=[Depends(dep.RequireRole(["superadmin", "client-admin"]))])
async def update_client(client_id: str, req: dep.ClientUpdateRequest, request: Request, current_user: dict = Depends(dep.get_current_user)):
    # Access Control: Client Admin can only update their own client
    if current_user["role"] != "superadmin":
        user_client_id = current_user.get("client_id") or db.get_client_id_by_user(current_user["id"])
        if not user_client_id or user_client_id != client_id:
             raise HTTPException(403, "Insufficient permissions to update this organization")

    update_data = req.dict(exclude_unset=True)
    result = db.update_client_details(client_id, update_data)
    if not result["success"]: raise HTTPException(400, detail=result.get("error"))
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], client_id, "CLIENT_UPDATED", "client", client_id, details=update_data, ip_address=ip)
    return {"status": "updated", "updated_fields": list(update_data.keys())}

@router.delete("/api/admin/clients/{client_id}", dependencies=[Depends(dep.RequireRole(["superadmin"]))])
async def delete_client(client_id: str, request: Request, current_user: dict = Depends(dep.get_current_user)):
    result = db.soft_delete_client(client_id)
    if not result["success"]: raise HTTPException(400, detail=result.get("error"))
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], db.get_client_id_by_user(current_user["id"]) or "system", "CLIENT_DELETED", "client", client_id, ip_address=ip)
    return {"status": "deleted"}

# =========================================================
# USERS
# =========================================================

@router.get("/api/admin/users")
async def admin_get_users(current_user: dict = Depends(dep.get_current_user)):
    role = current_user["role"]
    user_id = current_user["id"]
    perms = current_user.get("permissions", [])
    db.update_user_last_active(user_id)

    if role == "superadmin":
        return db.get_all_users_details(target_client_id=None)
    
    if role in ["client-admin", "admin"] or "user_read" in perms or "*" in perms:
        client_id = current_user.get("client_id") or db.get_client_id_by_user(user_id)
        if not client_id: return [] 
        return db.get_all_users_details(target_client_id=client_id)
    
    raise HTTPException(403, "Insufficient permissions")

@router.post("/api/admin/users")
async def admin_create_user(req: dep.RegisterRequest, request: Request, current_user: dict = Depends(dep.get_current_user)):
    role = current_user["role"]
    creator_id = current_user["id"]
    target_client_id = None

    if role == "superadmin":
        if not req.client_id: raise HTTPException(400, "Superadmin must provide client_id")
        target_client_id = req.client_id
    elif role in ["client-admin", "admin"] or "user_create" in current_user.get("permissions", []):
        target_client_id = current_user.get("client_id") or db.get_client_id_by_user(creator_id)
    else:
        raise HTTPException(403, "Insufficient permissions")

    result = db.create_user(req.username, req.email, req.password, target_client_id, req.role_id)
    if not result.get("success"): raise HTTPException(400, detail=result.get("error"))
    
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(creator_id, target_client_id, "USER_CREATED", "user", result["id"], details={"username": req.username}, ip_address=ip)
    return {"message": "User created", "user_id": result["id"]}

@router.patch("/api/admin/users/{user_id}")
async def update_user(user_id: str, req: dep.UserUpdateRequest, request: Request, current_user: dict = Depends(dep.get_current_user)):
    dep.verify_admin_access(current_user, user_id, required_permission="user_edit")
    if req.username and req.email:
        res = db.update_user(user_id, req.username, req.email, req.role_id)
        if not res.get("success"): raise HTTPException(400, res.get("error"))
    if req.is_active is not None:
        db.toggle_active_status("users", user_id, req.is_active)
    if req.password:
        db.reset_password(user_id, req.password)
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], current_user.get("client_id"), "USER_UPDATED", "user", user_id, ip_address=ip)
    return {"message": "User updated"}

@router.delete("/api/admin/users/{user_id}")
async def delete_user(user_id: str, request: Request, current_user: dict = Depends(dep.get_current_user)):
    dep.verify_admin_access(current_user, user_id, required_permission="user_delete")
    if not db.soft_delete_user(user_id): raise HTTPException(400, "Failed to delete")
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], current_user.get("client_id"), "USER_DELETED", "user", user_id, ip_address=ip)
    return {"message": "User deleted"}

@router.post("/api/admin/users/{user_id}/reset-password")
async def manual_reset(user_id: str, request: Request, current_user: dict = Depends(dep.get_current_user)):
    dep.verify_admin_access(current_user, user_id, required_permission="user_edit")
    temp_pw = ''.join(secrets.choice(string.ascii_letters + string.digits) for i in range(12))
    if not db.reset_password(user_id, temp_pw): raise HTTPException(400, "Failed to reset")
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], current_user.get("client_id"), "USER_PASSWORD_RESET", "user", user_id, ip_address=ip)
    return {"message": "Reset successful", "new_password": temp_pw}

# =========================================================
# DASHBOARD
# =========================================================

@router.get("/api/admin/dashboard")
async def get_dashboard(current_user: dict = Depends(dep.get_current_user)):
    # ... (Keeping the heavy logic here for now as it's specific to this view)
    # Ideally move to db/dashboard.py service
    role = current_user["role"]
    user_id = current_user["id"]
    
    if role == "superadmin":
        clients_db = db.get_all_clients_with_counts()
        total_vectors = sum([c.get('current_storage_gb', 0) * 1000 for c in clients_db]) 
        global_stats = db.get_global_stats()
        
        # Trends
        revenue_trend_raw = db.get_revenue_analytics(days=8)
        max_val = max(revenue_trend_raw) if revenue_trend_raw else 1
        revenue_trend_pct = [int((x / max_val) * 80) + 10 for x in revenue_trend_raw] if max_val > 0 else [10]*8

        client_list = []
        for c in clients_db:
            used = c.get('current_storage_gb', 0); limit = c.get('storage_limit_gb', 5)
            pct = int((used / limit) * 100) if limit > 0 else 0
            client_list.append({
                "name": c.get('name', 'Unnamed'),
                "used_gb": round(used, 2),
                "limit_gb": limit,
                "percent": pct,
                "status": "active" if pct < 90 else "critical"
            })

        # Infrastructure Telemetry
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        cpu_load = psutil.cpu_percent(interval=None)
        
        telemetry = {
            "cpu": { "usage": round(cpu_load, 1), "cores": psutil.cpu_count() },
            "memory": { 
                "total_gb": round(mem.total / (1024**3), 1), 
                "used_gb": round(mem.used / (1024**3), 1), 
                "percent": mem.percent 
            },
            "disk": { 
                "total_gb": round(disk.total / (1024**3), 1), 
                "used_gb": round(disk.used / (1024**3), 1), 
                "percent": disk.percent 
            },
            "uptime": int(time.time() - psutil.boot_time())
        }

        current_mrr = global_stats['mrr']
        prev_mrr = db.get_historical_revenue(days_ago=30)
        growth = round(((current_mrr - prev_mrr) / prev_mrr) * 100, 1) if prev_mrr > 0 else 100.0

        return {
            "role": "SUPERADMIN", "client_name": "System Command",
            "infra_health": round(100 - (cpu_load * 0.5 + mem.percent * 0.5), 1),
            "cpu_load": round(cpu_load, 1), "revenue_growth": growth,
            "active_nodes": len(client_list), "total_vectors": f"{int(total_vectors)}K", 
            "global_req_sec": global_stats["total_messages"], "revenue_mrr": f"${global_stats['mrr']:,}",
            "revenue_chart": revenue_trend_pct, "clients": client_list,
            "telemetry": telemetry
        }

    # Client Admin
    client_id = db.get_client_id_by_user(user_id)
    if not client_id: raise HTTPException(404, "Client context not found")
    metrics = db.get_client_metrics(client_id)
    doc_stats = dep.rag_storage.get_stats(client_id)
    
    storage_bytes = metrics["storage_used_bytes"] or 0
    storage_gb = round(storage_bytes / (1024 * 1024 * 1024), 2)
    token_usage = db.get_client_token_usage(client_id)
    est_cost = (storage_gb * 0.10) + (db.get_client_total_queries(client_id) * 0.05) + ((token_usage['input']+token_usage['output']) * 0.00002)

    return {
        "role": "CLIENTADMIN", "client_name": metrics["name"],
        "budget_total": 2000.0 if metrics.get("plan_tier") == 'enterprise' else 500.0,
        "budget_used": round(est_cost, 2), "token_split": token_usage, 
        "storage_gb": storage_gb, "storage_limit": float(metrics["storage_limit_gb"]),
        "total_documents": doc_stats.get("total_chunks", 0), 
        "avg_latency": db.get_client_avg_latency(client_id), 
        "latency_trend": db.get_client_latency_trend(client_id),
        "total_queries": db.get_client_total_queries(client_id), 
        "logs": db.get_recent_client_activity(client_id)
    }

# =========================================================
# KEYS, ROLES, DEPTS
# =========================================================

@router.get("/api/admin/keys")
async def list_keys(current_user: dict = Depends(dep.get_current_user)):
    return db.get_api_keys(current_user["id"], current_user["role"])

@router.post("/api/admin/keys")
async def create_key(req: dep.ApiKeyRequest, request: Request, current_user: dict = Depends(dep.get_current_user)):
    role = current_user["role"]
    client_id = req.client_id if role == "superadmin" and req.client_id else db.get_client_id_by_user(current_user["id"])
    result = db.create_api_key(current_user["id"], client_id, req.name, req.department_id)
    if not result["success"]: raise HTTPException(400, result["error"])
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], client_id, "API_KEY_CREATED", "api_key", result.get("id"), details={"name": req.name}, ip_address=ip)
    return result

@router.delete("/api/admin/keys/{key_id}")
async def delete_key(key_id: str, current_user: dict = Depends(dep.get_current_user)):
    # Verify ownership logic inside db action or simple check here
    db.delete_api_key(key_id) # Simplified, should verify owner
    return {"status": "deleted"}

@router.patch("/api/admin/keys/{key_id}")
async def toggle_key(key_id: str, req: dict, current_user: dict = Depends(dep.get_current_user)):
    status = req.get("is_active")
    if status is None: raise HTTPException(400, "is_active required")
    db.update_api_key_status(key_id, status)
    return {"status": "updated", "is_active": status}

@router.get("/api/admin/roles")
async def get_roles(client_id: Optional[str] = None, current_user: dict = Depends(dep.get_current_user)):
    target = client_id if current_user["role"] == "superadmin" else db.get_client_id_by_user(current_user["id"])
    return db.get_roles(target)

@router.post("/api/admin/roles")
async def upsert_role(role_data: dict, current_user: dict = Depends(dep.get_current_user)):
    # Simplified wrapper
    client_id = role_data.get("client_id") if current_user["role"] == "superadmin" else db.get_client_id_by_user(current_user["id"])
    return db.upsert_role(client_id, role_data)

@router.delete("/api/admin/roles/{role_id}")
async def delete_role(role_id: str, current_user: dict = Depends(dep.get_current_user)):
    client_id = db.get_client_id_by_user(current_user["id"])
    res = db.delete_role(role_id, client_id)
    if not res["success"]: raise HTTPException(400, res["error"])
    return {"status": "deleted"}

@router.get("/api/admin/departments")
async def get_depts(client_id: Optional[str] = None, current_user: dict = Depends(dep.get_current_user)):
    target = client_id if current_user["role"] == "superadmin" else db.get_client_id_by_user(current_user["id"])
    return db.get_departments(target)

@router.post("/api/admin/departments")
async def create_dept(data: dict, current_user: dict = Depends(dep.get_current_user)):
    client_id = data.get("client_id") if current_user["role"] == "superadmin" else db.get_client_id_by_user(current_user["id"])
    name = data.get("name")
    if not name: raise HTTPException(400, "Name required")
    return db.create_department(client_id, name)

@router.get("/api/admin/audit-logs")
async def audit_logs(
    page: int = 1, 
    limit: int = 20, 
    current_user: dict = Depends(dep.get_current_user)
):
    target = None if current_user["role"] == "superadmin" else db.get_client_id_by_user(current_user["id"])
    return db.get_audit_logs(target, page, limit)

# =========================================================
# REAL-TIME TELEMETRY
# =========================================================

@router.get("/api/admin/telemetry", dependencies=[Depends(dep.RequireRole(["superadmin", "client-admin"]))])
async def get_telemetry():
    """
    High-frequency endpoint for real-time infrastructure stats.
    """
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    return {
        "cpu": round(psutil.cpu_percent(interval=None), 1),
        "memory": mem.percent,
        "disk": disk.percent,
        "memory_details": {
            "used": round(mem.used / (1024**3), 2),
            "total": round(mem.total / (1024**3), 2)
        },
        "timestamp": time.time()
    }

# =========================================================
# SYSTEM SETTINGS (SuperAdmin)
# =========================================================

@router.get("/api/admin/settings", dependencies=[Depends(dep.RequireRole(["superadmin"]))])
async def admin_get_settings(current_user: dict = Depends(dep.get_current_user)):
    """Fetch all system settings"""
    settings_keys = [
        'maintenance_mode', 'maintenance_start_at', 'maintenance_end_at', 
        'maintenance_name', 'maintenance_id', 'maintenance_version', 'maintenance_core_version',
        'open_registration', 'global_rate_limit', 'cache_ttl'
    ]
    return {k: db.get_system_setting(k) for k in settings_keys}

@router.patch("/api/admin/settings/{key}", dependencies=[Depends(dep.RequireRole(["superadmin"]))])
async def admin_update_setting(key: str, req: dict, request: Request, current_user: dict = Depends(dep.get_current_user)):
    """Update a specific system setting"""
    value = req.get("value")
    if value is None: raise HTTPException(400, "Value required")
    db.update_system_setting(key, value)
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], "system", "SETTING_UPDATED", "system_setting", key, details={"value": value}, ip_address=ip)
    return {"status": "updated", "key": key, "value": value}
