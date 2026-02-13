import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import src.database.actions as db
import src.api.dependencies as dep
from src.api.limiter import limiter

router = APIRouter()

# Models
class SessionObj(BaseModel):
    id: str
    title: str = None
    created_at: str = None

class CreateSessionResp(BaseModel):
    id: str
    title: str

@router.get("/api/sessions", response_model=List[SessionObj])
async def list_sessions(current_user: dict = Depends(dep.get_current_user)):
    # db.get_sessions returns list of dicts, matches Pydantic model
    return db.get_sessions(current_user["id"], current_user["client_id"])

@router.post("/api/sessions", response_model=CreateSessionResp)
async def new_session(req: dep.SessionCreate, current_user: dict = Depends(dep.get_current_user)):
    user_id = current_user["id"]
    client_id = current_user["client_id"]
    sid = db.create_session(user_id, req.title, lazy=True, client_id=client_id)
    return {"id": sid, "title": req.title}

@router.delete("/api/sessions/{sid}")
async def delete_session(sid: str, request: Request, current_user: dict = Depends(dep.get_current_user)):
    db.delete_session(sid, current_user["id"], current_user["client_id"])
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_audit_event(current_user["id"], current_user.get("client_id"), "SESSION_DELETED", "session", sid, ip_address=ip)
    return {"status": "deleted"}

@router.get("/api/sessions/{sid}/messages")
async def get_messages(sid: str, current_user: dict = Depends(dep.get_current_user)):
    return db.get_all_messages(sid, current_user["id"], current_user["client_id"])

# --- CHAT & STREAMING ---

@router.post("/api/query")
async def query(
    background_tasks: BackgroundTasks,
    req: dep.QueryRequest, 
    request: Request
):
    q = req.query; sid = req.session_id; mode = getattr(req, "mode")
    user_id = dep.get_optional_user_id(request)
    client_id = db.get_client_id_by_user(user_id) if user_id else db.get_default_client_id()
    
    if not client_id: raise HTTPException(400, "Organization context missing.")
    
    # Check Server Load
    if dep.processing_lock.locked() and dep.wait_queue.qsize() >= dep.MAX_WAITING_USERS:
        raise HTTPException(503, detail="Server busy. Please try again.")

    # 1. Fetch User Scope
    # If standard user, scope to their Department. If SuperAdmin/ClientAdmin, usually Global (*), but logic handles arrays.
    department_ids = db.get_user_scope(user_id) if user_id else ["*"] 
    # Always include global scope (empty/null dept)
    if "global" not in department_ids: department_ids.append("global") # Just tag

    # 2. History
    history = db.get_chat_history(sid, user_id, client_id, limit=5) if (sid and user_id) else []

    # 3. Stream
    def sse():
        dep.wait_queue.put(1)
        try:
            with dep.processing_lock:
                if not dep.wait_queue.empty(): 
                    dep.wait_queue.get()
                    dep.wait_queue.task_done()
                
                # Retrieve & Generate
                stream = dep.rag_generator.generate_stream(
                    client_id=client_id,
                    query=q,
                    history=history,
                    aImode=mode,
                    department_ids=department_ids
                )
                
                full_resp = ""
                for token in stream:
                    full_resp += token
                    yield f"event: message\ndata: {json.dumps({'token': token})}\n\n"
                
                # Save Message (Requires User Context)
                if sid and user_id:
                    db.ensure_session_exists(sid, user_id, client_id)
                    db.add_message(sid, user_id, client_id, "user", q)
                    db.add_message(sid, user_id, client_id, "bot", full_resp)
                    
                    # Auto-Generate Title for new conversations
                    if len(history) == 0:
                        import threading
                        import asyncio
                        from src.rag.utils import generate_auto_title
                        print(f"✨ Triggering Auto-Title for session {sid}...")
                        
                        def run_auto_title():
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)
                            try:
                                loop.run_until_complete(generate_auto_title(
                                    dep.rag_generator,
                                    sid,
                                    q,
                                    full_resp,
                                    db.update_session_title,
                                    user_id,
                                    client_id
                                ))
                            finally:
                                loop.close()
                        
                        thread = threading.Thread(target=run_auto_title, daemon=True)
                        thread.start()
                
                yield "event: done\ndata: [DONE]\n\n"
                    
        except Exception as e:
            print(f"❌ SSE Error: {e}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        sse(), media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache", 
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*"
        }
    )

@router.post("/api/connect/{token}")
@router.post("/api/send/{token}")
@limiter.limit("20/minute")
async def public_api_endpoint(token: str, req: dep.PublicQueryRequest, request: Request):
    """
    Public Access Point via One-Time/Persistent Token.
    """
    key_data = db.validate_api_key(token)
    if not key_data or not key_data.get("valid"):
        raise HTTPException(401, "Invalid or Revoked API Key")
    
    client_id = key_data["client_id"]
    department_id = key_data.get("department_id")
    q = req.query

    if dep.processing_lock.locked() and dep.wait_queue.qsize() >= dep.MAX_WAITING_USERS:
        raise HTTPException(503, detail="Server overloaded.")

    def sse():
        dep.wait_queue.put(1)
        try:
            with dep.processing_lock:
                if not dep.wait_queue.empty(): 
                    dep.wait_queue.get()
                    dep.wait_queue.task_done()

                stream = dep.rag_generator.generate_stream(
                    client_id=client_id, 
                    query=q, 
                    history=[], # Stateless
                    aImode=getattr(req, "mode", "standard"),
                    department_ids=[department_id] if department_id else None
                )
                
                for token in stream:
                    yield f"event: message\ndata: {json.dumps({'token': token})}\n\n"
                
                yield "event: done\ndata: [DONE]\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        sse(), media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache", 
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*"
        }
    )
