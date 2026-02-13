import os
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, File, UploadFile, Request, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel

import src.database.actions as db
import src.api.dependencies as dep
from src.api.limiter import limiter

router = APIRouter()

# Response Models
class UploadResponse(BaseModel):
    status: str
    doc_id: str
    filename: str

class DocStats(BaseModel):
    total_chunks: int

@router.post("/api/upload", response_model=UploadResponse)
@limiter.limit("10/minute")
async def upload(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...), 
    department_id: Optional[str] = Form(None), 
    current_user: dict = Depends(dep.get_current_user)
):
    user_id = current_user["id"]
    client_id = db.get_client_id_by_user(user_id)
    if not client_id: raise HTTPException(400, "User is not associated with any organization.")

    # 1. Clean Data Scope Input
    sql_dept_id = None
    if department_id and department_id.lower() not in ["global", "null", ""]:
        sql_dept_id = department_id

    # Check file size
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)
    
    if not db.check_and_update_storage(client_id, file_size):
        raise HTTPException(400, detail="Storage Limit Exceeded.")

    try:
        # 2. Save File Physically
        saved_path = dep.rag_storage.save_file(client_id, file.file, file.filename)
    except Exception as e:
        raise HTTPException(500, detail=f"File save error: {str(e)}")

    # 3. Generate ID & Initialize Status
    doc_id = str(uuid.uuid4())
    dep.rag_storage.upload_progress[doc_id] = {
        "status": "starting", 
        "total_chunks": 0, 
        "indexed_chunks": 0
    }

    # 4. Save Metadata to SQL
    db.upload_document_metadata(client_id, sql_dept_id, user_id, file.filename, saved_path, file_size, doc_id)

    # 5. Trigger Background Task 
    vector_dept_tag = sql_dept_id if sql_dept_id else "global"
    
    background_tasks.add_task(
        dep.rag_storage.process_document_background,
        client_id,
        doc_id,
        file.filename,
        saved_path,
        vector_dept_tag 
    )
    
    # Audit Log
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(user_id, client_id, "DOCUMENT_UPLOADED", "document", doc_id, details={"filename": file.filename, "size_bytes": file_size}, ip_address=ip)

    return {"status": "queued", "doc_id": doc_id, "filename": file.filename}

@router.get("/api/upload_status/{doc_id}")
async def get_upload_status(doc_id: str, current_user: dict = Depends(dep.get_current_user)):
    return dep.rag_storage.get_status(doc_id)

@router.get("/api/files/{filename}")
async def serve_file(filename: str, current_user: dict = Depends(dep.get_current_user)):
    user_id = current_user["id"]
    client_id = db.get_client_id_by_user(user_id)
    file_path = dep.rag_storage.get_file_path(client_id, filename)
    if not os.path.exists(file_path): raise HTTPException(404, detail="File not found")
    return FileResponse(file_path)

@router.get("/api/stats", response_model=DocStats)
async def stats(current_user: dict = Depends(dep.get_current_user)):
    client_id = db.get_client_id_by_user(current_user["id"])
    if not client_id: return {"total_chunks": 0}
    return dep.rag_storage.get_stats(client_id)

@router.get("/api/docs")
async def docs(current_user: dict = Depends(dep.get_current_user)):
    client_id = db.get_client_id_by_user(current_user["id"])
    if not client_id: return {}
    
    # 1. Get raw documents from ChromaDB
    docs = dep.rag_storage.get_all_documents(client_id)
    
    # 2. Get department mapping for the organization
    departments = db.get_departments(client_id)
    dept_map = {d["id"]: d["name"] for d in departments}
    
    # 3. Enrich documents with human-readable names
    for doc_id in docs:
        dept_id = docs[doc_id].get("department_id")
        if dept_id and dept_id != "global":
            # Map the UUID to the name, fallback to UUID if name not found in SQL
            docs[doc_id]["department_id"] = dept_map.get(dept_id, dept_id)
        else:
            docs[doc_id]["department_id"] = "GLOBAL"
            
    return docs

@router.delete("/api/docs/{doc_id}")
async def delete_doc(doc_id: str, request: Request, current_user: dict = Depends(dep.get_current_user)):
    user_id = current_user["id"]
    client_id = db.get_client_id_by_user(user_id)
    if not client_id: raise HTTPException(400, "User is not associated with any organization.")
    
    success = dep.rag_storage.delete_document(client_id, doc_id)
    if not success:
        raise HTTPException(500, detail="Failed to delete document from storage.")
    
    # Audit Log
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(user_id, client_id, "DOCUMENT_DELETED", "document", doc_id, details={}, ip_address=ip)
    
    return {"status": "success", "message": "Document deleted"}
