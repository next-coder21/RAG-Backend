from fastapi import APIRouter
import src.database.actions as db
import src.api.dependencies as dep

router = APIRouter()

@router.get("/api/health")
async def health_check():
    """
    System Health Check Endpoint.
    Verifies Database Connection and RAG Core Status.
    """
    db_status = "unknown"
    try:
        # Lightweight query to verify DB connection
        stats = db.get_global_stats() 
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "online", 
        "database": db_status,
        "maintenance_mode": db.get_system_setting("maintenance_mode", False),
        "maintenance_start_at": db.get_system_setting("maintenance_start_at"),
        "maintenance_end_at": db.get_system_setting("maintenance_end_at"),
        "maintenance_name": db.get_system_setting("maintenance_name"),
        "maintenance_id": db.get_system_setting("maintenance_id"),
        "maintenance_version": db.get_system_setting("maintenance_version"),
        "maintenance_core_version": db.get_system_setting("maintenance_core_version"),
        "rag_core": "ready" if dep.rag_core else "initializing",
        "llm_loaded": "yes" if dep.rag_core and dep.rag_core.llm else "no"
    }
