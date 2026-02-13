import datetime
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from werkzeug.security import check_password_hash
from pydantic import BaseModel

import src.database.actions as db
import src.api.dependencies as dep
from src.api.limiter import limiter

router = APIRouter()

class LoginResponse(BaseModel):
    token: str
    user: dict
    message: str

@router.post("/api/login", response_model=LoginResponse)
@router.post("/api/super-admin/login", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login(req: dep.LoginRequest, request: Request, response: Response):
    identifier = req.username if req.username else req.email
    print(f"DEBUG LOGIN: identifier='{identifier}'")
    raw_user = db.get_user_by_identifier(identifier)
    print(f"DEBUG LOGIN: raw_user found? {bool(raw_user)}")
    
    if not raw_user: 
        print("DEBUG LOGIN: User not found")
        raise HTTPException(404, detail="Account not found.")

    user_id, username, pw_hash, role, role_id = raw_user
    is_valid = check_password_hash(pw_hash, req.password)
    print(f"DEBUG LOGIN: Password check result: {is_valid}")
    
    if not is_valid: 
        print("DEBUG LOGIN: Invalid password")
        raise HTTPException(401, detail="Invalid password")

    permissions = db.get_role_permissions(role_id)

    # Clean IP extraction
    ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0]
    db.log_user_login(user_id, ip, request.headers.get("User-Agent"))

    # 1. Fetch client branding
    client_id = db.get_client_id_by_user(user_id)
    client_info = db.get_client_by_id(client_id) if client_id else None
    logo = client_info.get("logo") if client_info else None

    # 1. Issue Access Token (24h for now to maintain Frontend parsing compatibility)
    # Ideally this would be 15mins, with Refresh Token handled by FE interceptor.
    access_token = jwt.encode(
         {"user_id": user_id, "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=24)},
         dep.SECRET_KEY, algorithm="HS256"
    )

    # 2. Issue Refresh Token (Secure, HttpOnly)
    refresh_token = db.create_refresh_token(user_id)
    
    # 3. Set Cookie
    # Note: secure=False for localhost dev. In production, use secure=True.
    response.set_cookie(
        key="refresh_token", 
        value=refresh_token, 
        httponly=True, 
        secure=False, 
        samesite="lax",
        max_age=7*24*60*60 # 7 Days
    )
    
    return {
        "token": access_token, 
        "user": {
            "username": username, 
            "role": role, 
            "client_id": client_id, 
            "client_name": client_info.get("name") if client_info else "HTI",
            "permissions": permissions,
            "logo": logo
        }, 
        "message": "Login successful"
    }

@router.post("/api/refresh")
async def refresh_session(request: Request, response: Response):
    """
    Exchanges a valid Refresh Token cookie for a new Access Token.
    Implements Token Rotation (Old Refresh Token is invalidated).
    """
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token: raise HTTPException(401, "No refresh token provided")
    
    user_id = db.validate_refresh_token(refresh_token)
    if not user_id: 
        response.delete_cookie("refresh_token")
        raise HTTPException(401, "Invalid or expired refresh token")
    
    # Issue New Pair
    new_access = jwt.encode(
         {"user_id": user_id, "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=24)},
         dep.SECRET_KEY, algorithm="HS256"
    )
    new_refresh = db.create_refresh_token(user_id)
    
    response.set_cookie(
        key="refresh_token", value=new_refresh, httponly=True, secure=False, samesite="lax", max_age=7*24*60*60
    )
    
    return {"token": new_access}

@router.post("/api/logout")
async def logout(response: Response, current_user: dict = Depends(dep.get_current_user)):
    """
    Logs out by clearing the refresh cookie.
    """
    db.revoke_all_user_tokens(current_user['id']) # Optional: Revoke all sessions for security
    response.delete_cookie("refresh_token")
    return {"message": "Logged out successfully"}

@router.post("/api/register")
async def register(req: dep.RegisterRequest):
    """
    DEPRECATED: Public registration is disabled.
    Users must be created by administrators.
    """
    raise HTTPException(
        status_code=403,
        detail="Public registration is disabled. Please contact your administrator to create an account."
    )
