import json
import os
import hashlib
import secrets
import string
import uuid
import psycopg2
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from src.database.config import Config
from src.database.connection import get_db_context
from src.utils.image_utils import process_and_save_logo

# ==========================================
# SYSTEM SETTINGS
# ==========================================

def get_system_setting(key, default=None):
    """Retrieves a global system setting by key"""
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT value FROM system_settings WHERE key = %s", (key,))
        row = c.fetchone()
        if row:
            val = row[0]
            if isinstance(val, str):
                try:
                    return json.loads(val)
                except:
                    return val
            return val
        return default

def sync_maintenance_json():
    """Writes current maintenance status to a JSON file in the frontend assets."""
    m_mode = get_system_setting("maintenance_mode", False)
    m_start = get_system_setting("maintenance_start_at")
    m_end = get_system_setting("maintenance_end_at")
    m_name = get_system_setting("maintenance_name", "System Maintenance")
    m_id = get_system_setting("maintenance_id", "N/A")
    m_version = get_system_setting("maintenance_version", "N/A")
    m_core_version = get_system_setting("maintenance_core_version", "N/A")
    
    data = {
        "maintenance_mode": m_mode,
        "maintenance_start_at": m_start,
        "maintenance_end_at": m_end,
        "maintenance_name": m_name,
        "maintenance_id": m_id,
        "maintenance_version": m_version,
        "maintenance_core_version": m_core_version,
        "last_updated": datetime.now().isoformat()
    }
    
    # Path relative to backend root
    path = os.path.join("..", "frontend", "src", "assets", "maintenance.json")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Failed to sync maintenance JSON: {e}")

def update_system_setting(key, value):
    """Updates or inserts a global system setting"""
    with get_db_context() as conn:
        c = conn.cursor()
        json_val = json.dumps(value)
        c.execute("""
            INSERT INTO system_settings (key, value, updated_at) 
            VALUES (%s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (key) DO UPDATE SET 
                value = EXCLUDED.value,
                updated_at = EXCLUDED.updated_at
        """, (key, json_val))
        conn.commit()
    
    # Sync to frontend JSON if it's a maintenance key
    maintenance_keys = [
        'maintenance_mode', 'maintenance_start_at', 'maintenance_end_at',
        'maintenance_name', 'maintenance_id', 'maintenance_version', 'maintenance_core_version'
    ]
    if key in maintenance_keys:
        sync_maintenance_json()
        
    return True

# --- FILE STORAGE FOR CHATS ---
BASE_DIR = os.getcwd()
CHAT_STORAGE_DIR = os.path.join(BASE_DIR, "client_storage")
MAX_CHAT_STORAGE_MB = 20 # User requested 20mb limit

# ==========================================
# 1. HELPERS
# ==========================================

def get_default_client_id():
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT id FROM clients WHERE name = 'Default Organization'")
        result = c.fetchone()
        return result[0] if result else None

def generate_custom_token():
    alphabet = string.ascii_lowercase + string.digits
    parts = [''.join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4)]
    return f"HTA{''.join(parts)}"

# ==========================================
# 2. AUTHENTICATION & SESSION CHECKS
# ==========================================

def get_user_by_identifier(identifier):
    user = None
    with get_db_context() as conn:
        c = conn.cursor()
        # Include role_id in fetch
        c.execute("""
            SELECT u.id, u.username, u.password_hash, u.role, u.client_id, u.is_active, c.is_active, u.role_id 
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE (u.username = %s OR u.email = %s) AND u.deleted_at IS NULL
        """, (identifier, identifier))
        user = c.fetchone()
        
    if user:
        if user[5] is False: return None # User banned
        if user[4] and user[6] is False: return None # Client suspended
        # Return: (id, username, password_hash, legacy_role, role_id)
        return (user[0], user[1], user[2], user[3], user[7]) 
    return None

def check_user_session_valid(user_id):
    result = None
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT u.last_active, u.role, u.is_active, u.deleted_at, c.is_active 
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE u.id = %s
        """, (user_id,))
        result = c.fetchone()

    if not result: return False, "User not found"
    
    last_active, role, is_active, deleted_at, client_active = result
    
    if deleted_at is not None: return False, "Account deleted"
    if not is_active: return False, "Account suspended"
    
    # Enforce Client Suspension
    if client_active is False: 
        return False, "Organization suspended"
    
    if last_active and (datetime.utcnow() - last_active > timedelta(hours=Config.SESSION_TIMEOUT_HOURS)):
        return False, "Session expired"

    return True, role

def get_user_auth_context(user_id):
    """
    Retrieves full context for a user including permissions.
    Returns dict with role, role_id, client_id, and permissions or None.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT u.role, u.role_id, u.client_id, r.permissions 
                FROM users u
                LEFT JOIN roles r ON u.role_id = r.id
                WHERE u.id = %s
            """, (user_id,))
            row = c.fetchone()
            
            if row:
                role, role_id, client_id, perms_raw = row
                perms = []
                
                if perms_raw:
                    if isinstance(perms_raw, str):
                        try:
                            perms = json.loads(perms_raw)
                        except json.JSONDecodeError:
                            print(f"Invalid JSON in permissions for user {user_id}")
                            perms = []
                    else:
                        perms = perms_raw
                        
                return {
                    "role": role, 
                    "role_id": role_id, 
                    "client_id": client_id, 
                    "permissions": perms
                }
                
    except psycopg2.Error as e:
        print(f"Database error getting user auth context for {user_id}: {e}")
    except Exception as e:
        print(f"Unexpected error getting user auth context for {user_id}: {e}")
    
    return None

def update_user_activity(user_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET last_active = %s WHERE id = %s", (datetime.utcnow(), user_id))
        conn.commit()

def log_user_login(user_id, ip, device):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("INSERT INTO login_logs (user_id, ip_address, device_info) VALUES (%s, %s, %s)", (user_id, ip, device))
        c.execute("UPDATE users SET last_active = %s WHERE id = %s", (datetime.utcnow(), user_id))
        conn.commit()

def create_refresh_token(user_id):
    """Generates a secure refresh token and stores hash."""
    raw_token = secrets.token_urlsafe(64)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires_at = datetime.utcnow() + timedelta(days=7)
    
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("""
            INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at)
            VALUES (%s, %s, %s, %s)
        """, (str(uuid.uuid4()), user_id, token_hash, expires_at))
        conn.commit()
    
    return raw_token

def validate_refresh_token(raw_token):
    """Checks validity, Rotates token, and Returns user_id."""
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT id, user_id, expires_at, revoked 
            FROM refresh_tokens 
            WHERE token_hash = %s
        """, (token_hash,))
        row = c.fetchone()
        
        if not row: return None
        token_id, user_id, expires_at, revoked = row
        
        if revoked or datetime.utcnow() > expires_at: 
            return None
        
        # Rotate: Revoke this one
        c.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE id = %s", (token_id,))
        conn.commit()
        
        return user_id

def revoke_all_user_tokens(user_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE user_id = %s", (user_id,))
        conn.commit()

# ==========================================
# 3. CLIENT MANAGEMENT
# ==========================================

def create_client_with_admin(name, admin_email, admin_password, max_users=5, storage_limit_gb=1, domain_prefix="", contact_name="", contact_phone="", plan_tier="standard", logo=None, interface_density="spacious"):
    try:
        # Enforce Plan Limits
        plan_lower = plan_tier.lower()
        if plan_lower == 'professional':
            if max_users == 5: max_users = 20 # Upgrade default if not overridden
            retention_days = 45
        elif plan_lower == 'enterprise':
            # Enterprise defaults if not set
            if max_users == 5: max_users = 1000 # "Unlimited" proxy
            retention_days = 90
        else:
            # Standard
            max_users = 5
            retention_days = 30

        with get_db_context() as conn:
            c = conn.cursor()
            client_id = str(uuid.uuid4())
            
            # Process logo if provided (base64)
            logo_path = None
            if logo and logo.startswith("data:image"):
                logo_path = process_and_save_logo(logo, client_id, CHAT_STORAGE_DIR)
            elif logo: # Already a path or partial path
                logo_path = logo

            c.execute("""
                INSERT INTO clients (id, name, max_users, storage_limit_gb, storage_used_bytes, is_active, domain_prefix, contact_name, contact_phone, plan_tier, audit_retention_days, logo, interface_density) 
                VALUES (%s, %s, %s, %s, 0, TRUE, %s, %s, %s, %s, %s, %s, %s)
            """, (client_id, name, max_users, storage_limit_gb, domain_prefix, contact_name, contact_phone, plan_tier, retention_days, logo_path, interface_density))
            
            # 2. Create "Client Admin" Role for RBAC
            role_id = str(uuid.uuid4())
            # Admin Role has Wildcard (*) permissions and scope
            c.execute("""
                INSERT INTO roles (id, client_id, name, description, permissions, department_scope, is_system)
                VALUES (%s, %s, 'Admin', 'Full administrative access', '["*"]', '["*"]', TRUE)
            """, (role_id, client_id))

            # 3. Create Admin User linked to that Role
            user_id = str(uuid.uuid4())
            pw_hash = generate_password_hash(admin_password)
            username = admin_email.split('@')[0]
            
            c.execute("""
                INSERT INTO users (id, client_id, username, email, password_hash, role, role_id, is_active, last_active) 
                VALUES (%s, %s, %s, %s, %s, 'client-admin', %s, TRUE, %s)
            """, (user_id, client_id, username, admin_email, pw_hash, role_id, datetime.utcnow()))
            
            conn.commit()
            return {"success": True, "client_id": client_id, "user_id": user_id}
            
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_all_clients_with_counts():
    clients = []
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT 
                c.id, c.name, c.max_users, c.is_active, c.storage_limit_gb, c.storage_used_bytes, 
                c.domain_prefix, c.contact_name, c.contact_phone, c.plan_tier, 
                COUNT(u.id) as user_count, c.logo, c.interface_density,
                (SELECT email FROM users WHERE client_id = c.id AND role = 'client-admin' LIMIT 1) as admin_email
            FROM clients c
            LEFT JOIN users u ON c.id = u.client_id AND u.deleted_at IS NULL
            WHERE c.deleted_at IS NULL
            GROUP BY c.id
            ORDER BY c.created_at DESC
        """)
        rows = c.fetchall()
        for r in rows:
            used_gb = round(r[5] / (1024 * 1024 * 1024), 2) if r[5] else 0
            clients.append({
                "id": r[0], "name": r[1], "max_users": r[2], "is_active": r[3], "storage_limit_gb": r[4], "current_storage_gb": used_gb,
                "domain_prefix": r[6], "contact_name": r[7], "contact_phone": r[8], "plan_tier": r[9], "current_users": r[10], 
                "logo": r[11], "interface_density": r[12] if len(r) > 12 else "spacious", "admin_email": r[13] if len(r) > 13 else None
            })
    return clients

def update_client_details(client_id, data: dict):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            valid_fields = {k: v for k, v in data.items() if v is not None}
            allowed_columns = ['name', 'domain_prefix', 'contact_name', 'contact_phone', 'max_users', 'storage_limit_gb', 'plan_tier', 'is_active', 'logo', 'interface_density']
            
            set_clauses = []
            params = []
            for key, value in valid_fields.items():
                if key in allowed_columns:
                    # Process logo if it's base64
                    if key == 'logo' and value and value.startswith("data:image"):
                        value = process_and_save_logo(value, client_id, CHAT_STORAGE_DIR)
                        
                    set_clauses.append(f"{key} = %s")
                    params.append(value)
            
            if not set_clauses: return {"success": False, "error": "No fields"}

            query = f"UPDATE clients SET {', '.join(set_clauses)} WHERE id = %s"
            params.append(client_id)
            c.execute(query, tuple(params))

            # --- Handle Admin User Updates ---
            admin_email = valid_fields.get("admin_email")
            admin_password = valid_fields.get("admin_password")

            if admin_email or admin_password:
                user_set_clauses = []
                user_params = []

                if admin_email:
                    user_set_clauses.append("email = %s")
                    user_params.append(admin_email)
                    # Also update username if it was derived from email?
                    # Generally safer to keep username stable or update it too if it was derived.
                    user_set_clauses.append("username = %s")
                    user_params.append(admin_email.split('@')[0])

                if admin_password:
                    user_set_clauses.append("password_hash = %s")
                    user_params.append(generate_password_hash(admin_password))

                if user_set_clauses:
                    user_query = f"UPDATE users SET {', '.join(user_set_clauses)} WHERE client_id = %s AND role = 'client-admin'"
                    user_params.append(client_id)
                    c.execute(user_query, tuple(user_params))

            # --- Sync is_active status to all users ---
            if 'is_active' in valid_fields:
                client_status = valid_fields['is_active']
                sync_query = "UPDATE users SET is_active = %s WHERE client_id = %s"
                c.execute(sync_query, (client_status, client_id))

            conn.commit()
            return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_client_by_id(client_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT id, name, logo, plan_tier, interface_density FROM clients WHERE id = %s", (client_id,))
        row = c.fetchone()
        if not row: return None
        return {"id": row[0], "name": row[1], "logo": row[2], "plan_tier": row[3], "interface_density": row[4]}

def soft_delete_client(client_id):
    """Soft delete a client by setting deleted_at timestamp"""
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                UPDATE clients 
                SET deleted_at = %s 
                WHERE id = %s AND deleted_at IS NULL
            """, (datetime.utcnow(), client_id))
            
            if c.rowcount == 0:
                return {"success": False, "error": "Client not found or already deleted"}
            
            # Deactivate all users for this client
            c.execute("UPDATE users SET is_active = FALSE WHERE client_id = %s", (client_id,))
            
            conn.commit()
            return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_client_id_by_user(user_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT client_id FROM users WHERE id = %s", (user_id,))
        res = c.fetchone()
        return res[0] if res else None

def check_and_update_storage(client_id, new_file_size_bytes):
    """
    Checks if client has enough storage. 
    Note: Actual update happens in upload_document_metadata for atomicity with file insert.
    This function acts as a pre-check.
    """
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT storage_limit_gb, storage_used_bytes FROM clients WHERE id = %s", (client_id,))
        row = c.fetchone()
        if not row: return False # Client not found
        
        limit_gb, used_bytes = row
        limit_bytes = limit_gb * 1024 * 1024 * 1024
        
        if (used_bytes + new_file_size_bytes) > limit_bytes:
            return False
            
        return True
def get_client_metrics(client_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("SELECT name, storage_limit_gb, storage_used_bytes, plan_tier, interface_density FROM clients WHERE id = %s", (client_id,))
        row = c.fetchone()
        if row:
            return {
                "name": row[0],
                "storage_limit_gb": row[1],
                "storage_used_bytes": row[2],
                "storage_used_bytes": row[2],
                "plan_tier": row[3],
                "interface_density": row[4] if len(row) > 4 else "spacious"
            }
        return {"name": "Unknown", "storage_limit_gb": 1, "storage_used_bytes": 0, "plan_tier": "standard", "interface_density": "spacious"}

# ==========================================
# 4. USER MANAGEMENT (CRUD)
# ==========================================

def update_user_last_active(user_id):
    """
    Update user's last_active timestamp to NOW.
    Used to track online status and activity.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                UPDATE users 
                SET last_active = NOW() 
                WHERE id = %s
            """, (user_id,))
            conn.commit()
            return True
    except Exception as e:
        print(f"Error updating last_active: {e}")
        return False

def get_all_users_details(target_client_id=None):
    users = []
    with get_db_context() as conn:
        c = conn.cursor()
        query = """
            SELECT u.id, u.username, u.email, u.last_active, u.role, u.is_active, c.name, u.client_id, r.name, c.is_active,
                   CASE WHEN u.last_active > NOW() - INTERVAL '5 minutes' 
                        THEN TRUE ELSE FALSE END as is_online
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            LEFT JOIN roles r ON u.role_id = r.id
            WHERE u.deleted_at IS NULL
        """
        params = []
        if target_client_id:
            query += " AND u.client_id = %s"
            params.append(target_client_id)
        query += " ORDER BY u.last_active DESC NULLS LAST"
        c.execute(query, tuple(params))
        rows = c.fetchall()
        for r in rows:
            users.append({
                "id": r[0], "username": r[1], "email": r[2], "last_active": r[3].isoformat() if r[3] else None,
                "role": r[4], "is_active": r[5], "client_name": r[6] or "System", "client_id": r[7], "role_name": r[8] or "No Role",
                "client_is_active": r[9] if r[9] is not None else True,
                "is_online": r[10] if r[10] is not None else False  # Online status
            })
    return users

def create_user(username, email, password, client_id, role_id=None):
    try:
        with get_db_context() as conn:
            c = conn.cursor()

            # Check User Limits
            c.execute("SELECT max_users, (SELECT COUNT(*) FROM users WHERE client_id = %s AND deleted_at IS NULL) as current_count FROM clients WHERE id = %s", (client_id, client_id))
            row = c.fetchone()
            if row:
                limit, current = row
                if current >= limit:
                    return {"success": False, "error": f"User limit reached ({limit}). Please upgrade your plan."}

            # 1. Format Validation
            if not username or len(username) < 3:
                return {"success": False, "error": "Username must be at least 3 characters."}
            if not email or "@" not in email:
                return {"success": False, "error": "Invalid email format."}
            if not password or len(password) < 6:
                return {"success": False, "error": "Password must be at least 6 characters."}

            # 2. Duplicate Checks
            c.execute("SELECT id FROM users WHERE username = %s AND deleted_at IS NULL", (username,))
            if c.fetchone():
                return {"success": False, "error": "Username is already taken."}
            
            c.execute("SELECT id FROM users WHERE email = %s AND deleted_at IS NULL", (email,))
            if c.fetchone():
                return {"success": False, "error": "Email is already registered."}

            try:
                user_id = str(uuid.uuid4())
                pw_hash = generate_password_hash(password)
                c.execute("""
                    INSERT INTO users (id, client_id, username, email, password_hash, role, role_id, is_active, last_active) 
                    VALUES (%s, %s, %s, %s, %s, 'user', %s, TRUE, %s)
                """, (user_id, client_id, username, email, pw_hash, role_id, datetime.utcnow()))
                conn.commit()
                return {"success": True, "id": user_id}
            except Exception as e:
                conn.rollback()
                return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}

def update_user(user_id, username, email, role_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()

            # 1. Format Validation
            if not username or len(username) < 3:
                return {"success": False, "error": "Username must be at least 3 characters."}
            if not email or "@" not in email:
                return {"success": False, "error": "Invalid email format."}

            # 2. Duplicate Checks (excluding self)
            c.execute("SELECT id FROM users WHERE username = %s AND id != %s AND deleted_at IS NULL", (username, user_id))
            if c.fetchone():
                return {"success": False, "error": "Username is already taken."}
            
            c.execute("SELECT id FROM users WHERE email = %s AND id != %s AND deleted_at IS NULL", (email, user_id))
            if c.fetchone():
                return {"success": False, "error": "Email is already registered."}

            c.execute("UPDATE users SET username=%s, email=%s, role_id=%s WHERE id=%s", (username, email, role_id, user_id))
            conn.commit()
            return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

def soft_delete_user(user_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET deleted_at=%s WHERE id=%s", (datetime.utcnow(), user_id))
        conn.commit()
        return True

def reset_password(user_id, new_password):
    with get_db_context() as conn:
        pw_hash = generate_password_hash(new_password)
        c = conn.cursor()
        c.execute("UPDATE users SET password_hash=%s WHERE id=%s", (pw_hash, user_id))
        conn.commit()
        return True

def toggle_active_status(table, entity_id, status):
    """
    Toggles the active status of users or clients.
    Uses strict whitelist validation to prevent SQL injection.
    """
    # Strict whitelist with explicit mapping
    ALLOWED_TABLES = {
        'users': 'users',
        'clients': 'clients'
    }
    
    if table not in ALLOWED_TABLES:
        return False
    
    with get_db_context() as conn:
        c = conn.cursor()
        # Use validated table name
        safe_table = ALLOWED_TABLES[table]
        query = f"UPDATE {safe_table} SET is_active = %s WHERE id = %s"
        c.execute(query, (status, entity_id))
        conn.commit()
        return True

# ==========================================
# 5. API KEY MANAGEMENT
# ==========================================

def create_api_key(user_id, client_id, name, department_id=None):
    """
    Creates a new API key for a client with optional department scope.
    Returns success dict with token or error dict.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            # Check API key limit
            c.execute("SELECT COUNT(*) FROM api_keys WHERE client_id = %s", (client_id,))
            if c.fetchone()[0] >= 2: 
                return {"success": False, "error": "API key limit reached (max 2 per client)"}
            
            # Generate unique token
            token = generate_custom_token()
            key_id = str(uuid.uuid4())
            
            # Insert new API key
            c.execute(
                "INSERT INTO api_keys (id, client_id, created_by, name, access_token, department_id) VALUES (%s, %s, %s, %s, %s, %s)", 
                (key_id, client_id, user_id, name, token, department_id)
            )
            conn.commit()
            
            return {"success": True, "token": token, "name": name, "id": key_id}
            
    except psycopg2.Error as e:
        print(f"Database error creating API key: {e}")
        return {"success": False, "error": f"Database error: {str(e)}"}
    except Exception as e:
        print(f"Unexpected error creating API key: {e}")
        return {"success": False, "error": str(e)}

def get_api_key_by_id(key_id):
    """
    Get API key details by ID for ownership verification.
    Returns dict with id, client_id, name, is_active, created_by or None if not found.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT id, client_id, name, is_active, created_by
                FROM api_keys 
                WHERE id = %s
            """, (key_id,))
            row = c.fetchone()
            
            if not row:
                return None
                
            return {
                "id": row[0],
                "client_id": row[1],
                "name": row[2],
                "is_active": row[3],
                "created_by": row[4]
            }
    except Exception as e:
        print(f"Error getting API key by ID: {e}")
        return None

def get_api_keys(user_id, role):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            if role == "superadmin":
                c.execute("""
                    SELECT k.id, k.name, k.access_token, k.is_active, k.usage_count, k.last_used_at, c.name, k.created_at, c.is_active, k.client_id
                    FROM api_keys k JOIN clients c ON k.client_id = c.id
                """)
            else:
                c.execute("""
                    SELECT k.id, k.name, k.access_token, k.is_active, k.usage_count, k.last_used_at, 'My Organization', k.created_at, TRUE, k.client_id
                    FROM api_keys k WHERE k.client_id = (SELECT client_id FROM users WHERE id = %s)
                """, (user_id,))
            
            rows = c.fetchall()
            return [{
                "id": r[0], "name": r[1], "token": r[2], "is_active": r[3],
                "usage_count": r[4], "last_used": str(r[5]) if r[5] else "Never",
                "client_name": r[6], "created_at": str(r[7]),
                "client_is_active": r[8] if r[8] is not None else True,
                "client_id": r[9]
            } for r in rows]
    except Exception:
        return []

def delete_api_key(key_id):
    with get_db_context() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM api_keys WHERE id = %s", (key_id,))
        conn.commit()
        return True

def update_api_key_status(key_id, is_active):
    """
    Update API key active status (True or False).
    Allows both activation and deactivation of keys.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                UPDATE api_keys 
                SET is_active = %s
                WHERE id = %s
            """, (is_active, key_id))
            conn.commit()
            return True
    except Exception as e:
        print(f"Error updating API key status: {e}")
        return False

def validate_api_key(token):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT k.client_id, k.is_active, k.department_id, c.is_active 
                FROM api_keys k
                JOIN clients c ON k.client_id = c.id
                WHERE k.access_token = %s
            """, (token,))
            row = c.fetchone()
            
            # Check Key Active AND Client Active
            if row and row[1] and row[3]:
                c.execute("UPDATE api_keys SET usage_count = usage_count + 1, last_used_at = NOW() WHERE access_token = %s", (token,))
                conn.commit()
                return {"client_id": row[0], "valid": True, "department_id": row[2]}
    except Exception:
        pass
    return None

# ==========================================
# 6. DEPARTMENT MANAGEMENT
# ==========================================

def get_departments(client_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            query = """
                SELECT d.id, d.name, c.name, c.domain_prefix, d.client_id
                FROM departments d
                JOIN clients c ON d.client_id = c.id
            """
            params = []
            
            if client_id:
                query += " WHERE d.client_id = %s"
                params.append(client_id)
                
            query += " ORDER BY c.name ASC, d.name ASC"
            c.execute(query, tuple(params))
            
            return [{
                "id": r[0], 
                "name": r[1],
                "client_name": r[2],
                "client_prefix": r[3],
                "client_id": r[4]
            } for r in c.fetchall()]
    except Exception:
        return []

def create_department(client_id, name):
    try:
        with get_db_context() as conn:
            try:
                c = conn.cursor()
                dept_id = str(uuid.uuid4())
                c.execute("INSERT INTO departments (id, client_id, name) VALUES (%s, %s, %s)", (dept_id, client_id, name))
                conn.commit()
                return {"success": True, "id": dept_id}
            except Exception as e:
                conn.rollback()
                return {"success": False, "error": str(e)} 
    except Exception as e:
        return {"success": False, "error": str(e)}

# ==========================================
# 7. ROLE MANAGEMENT (RBAC)
# ==========================================

def get_roles(client_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            query = """
                SELECT r.id, r.name, r.description, r.is_system, r.permissions, r.department_scope, COUNT(u.id), c.name, c.domain_prefix, r.client_id
                FROM roles r
                LEFT JOIN users u ON r.id = u.role_id AND u.deleted_at IS NULL
                LEFT JOIN clients c ON r.client_id = c.id
            """
            params = []
            
            if client_id:
                query += " WHERE r.client_id = %s"
                params.append(client_id)
                
            query += " GROUP BY r.id, c.name, c.domain_prefix, r.client_id ORDER BY c.name ASC, r.is_system DESC, r.name ASC"
            
            c.execute(query, tuple(params))
            rows = c.fetchall()
            return [{
                "id": r[0], "name": r[1], "description": r[2], "is_system": r[3],
                "permissions": r[4], "departments": r[5], "users_count": r[6],
                "client_name": r[7] or "System Default", 
                "client_prefix": r[8],
                "client_id": r[9]
            } for r in rows]
    except Exception:
        return []

def upsert_role(client_id, role_data):
    try:
        with get_db_context() as conn:
            try:
                c = conn.cursor()
                name = role_data.get('name')
                description = role_data.get('description')
                permissions = json.dumps(role_data.get('permissions', []))
                departments = json.dumps(role_data.get('departments', []))
                role_id = role_data.get('id')

                if role_id:
                    # SECURITY FIX: Only allow updating non-system roles that belong to this client
                    # Previous logic had OR condition that could allow system role updates
                    c.execute("""
                        UPDATE roles SET name=%s, description=%s, permissions=%s, department_scope=%s 
                        WHERE id=%s AND client_id=%s AND is_system=FALSE
                    """, (name, description, permissions, departments, role_id, client_id))
                    
                    if c.rowcount == 0:
                        # Check why update failed
                        c.execute("SELECT is_system, client_id FROM roles WHERE id=%s", (role_id,))
                        existing = c.fetchone()
                        if not existing:
                            return {"success": False, "error": "Role not found"}
                        if existing[0]:  # is_system
                            return {"success": False, "error": "Cannot modify system roles"}
                        if existing[1] != client_id:
                            return {"success": False, "error": "Unauthorized to modify this role"}
                        return {"success": False, "error": "Update failed"}
                else:
                    role_id = str(uuid.uuid4())
                    c.execute("""
                        INSERT INTO roles (id, client_id, name, description, permissions, department_scope, is_system)
                        VALUES (%s, %s, %s, %s, %s, %s, FALSE)
                    """, (role_id, client_id, name, description, permissions, departments))
                    
                conn.commit()
                return {"success": True, "id": role_id}
            except Exception as e:
                conn.rollback()
                return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}

def delete_role(role_id, client_id):
    """Delete a role with comprehensive validation."""
    try:
        with get_db_context() as conn:
            try:
                c = conn.cursor()
                
                # Step 1: Check if role exists and get its properties
                c.execute("SELECT is_system, client_id FROM roles WHERE id = %s", (role_id,))
                role = c.fetchone()
                
                if not role:
                    return {"success": False, "error": "Role not found"}
                
                is_system, role_client_id = role[0], role[1]
                
                # Step 2: Prevent deletion of system roles
                if is_system:
                    return {"success": False, "error": "Cannot delete system roles"}
                
                # Step 3: Verify authorization
                if role_client_id != client_id:
                    return {"success": False, "error": "Unauthorized to delete this role"}
                
                # Step 4: Check for assigned users
                c.execute("""
                    SELECT COUNT(*) FROM users 
                    WHERE role_id = %s AND deleted_at IS NULL
                """, (role_id,))
                user_count = c.fetchone()[0]
                
                if user_count > 0:
                    return {
                        "success": False, 
                        "error": f"Cannot delete role assigned to {user_count} user(s). Please reassign users first."
                    }
                
                # Step 5: Delete the role
                c.execute("DELETE FROM roles WHERE id = %s", (role_id,))
                conn.commit()
                return {"success": True}
                
            except Exception as e:
                conn.rollback()
                return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}

# ==========================================
# 8. DOCUMENT ACCESS CONTROL (CORE LOGIC)
# ==========================================

def get_accessible_documents(user_id, client_id, is_super_admin=False):
    """
    Enforces RBAC:
    1. Super Admin sees all.
    2. Users see docs matching their Role's department scope OR Global docs.
    """
    with get_db_context() as conn:
        c = conn.cursor()
        
        query = """
            SELECT d.id, d.filename, d.created_at, dept.name, u.username, d.file_size_bytes
            FROM documents d
            LEFT JOIN departments dept ON d.department_id = dept.id
            LEFT JOIN users u ON d.uploaded_by = u.id
        """
        params = []

        if not is_super_admin:
            # 1. Get User's Role Scope
            c.execute("SELECT r.department_scope FROM users u JOIN roles r ON u.role_id = r.id WHERE u.id = %s", (user_id,))
            row = c.fetchone()
            
            # Default to no access if no role found
            dept_scope = row[0] if row else []
            
            query += " WHERE d.client_id = %s"
            params.append(client_id)

            # 2. Check Department Scope
            # If scope contains "*", they see everything (no extra filter needed beyond client_id)
            if "*" not in dept_scope:
                if not dept_scope: 
                    # If scope is empty, they ONLY see Global files
                    query += " AND d.department_id IS NULL"
                else:
                    # They see their scoped departments OR Global files
                    query += " AND (d.department_id = ANY(%s) OR d.department_id IS NULL)"
                    params.append(dept_scope)
        else:
            # Superadmin filter: just client_id (if provided in context) or all
            # Assuming client_id is passed for context:
            query += " WHERE d.client_id = %s"
            params.append(client_id)
        
        query += " ORDER BY d.created_at DESC"
        c.execute(query, tuple(params))
        
        return [{
            "id": r[0], 
            "filename": r[1], 
            "created_at": r[2].isoformat(),
            "department": r[3] or "Global / General", # Handle NULL name
            "uploaded_by": r[4], 
            "size": r[5]
        } for r in c.fetchall()]

def upload_document_metadata(client_id, department_id, uploader_id, filename, file_path, size, doc_id=None):
    try:
        with get_db_context() as conn:
            try:
                c = conn.cursor()
                final_doc_id = doc_id if doc_id else str(uuid.uuid4())
                c.execute("INSERT INTO documents (id, client_id, department_id, uploaded_by, filename, file_path, file_size_bytes) VALUES (%s, %s, %s, %s, %s, %s, %s)", 
                          (final_doc_id, client_id, department_id, uploader_id, filename, file_path, size))
                c.execute("UPDATE clients SET storage_used_bytes = storage_used_bytes + %s WHERE id = %s", (size, client_id))
                conn.commit()
                return {"success": True, "id": final_doc_id}
            except Exception as e:
                conn.rollback()
                return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}


def delete_document_metadata(client_id, doc_id):
    """
    Deletes document metadata and returns its file path for physical deletion.
    Updates the client's used storage.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # 1. Get file path and size before deleting
            c.execute("SELECT file_path, file_size_bytes FROM documents WHERE id = %s AND client_id = %s", (doc_id, client_id))
            row = c.fetchone()
            if not row:
                return None
            
            file_path, size = row
            
            # 2. Delete metadata
            c.execute("DELETE FROM documents WHERE id = %s AND client_id = %s", (doc_id, client_id))
            
            # 3. Update storage count
            c.execute("UPDATE clients SET storage_used_bytes = GREATEST(0, storage_used_bytes - %s) WHERE id = %s", (size, client_id))
            
            conn.commit()
            return file_path
    except Exception as e:
        print(f"Error deleting document metadata: {e}")
        return None

# ==========================================
# 6. SESSIONS & MESSAGES (CHAT)
# ==========================================

def create_session(user_id, title="New Chat", existing_id=None, lazy=False, client_id=None):
    """
    Creates a session ID. 
    If lazy=True, does NOT insert into DB (returns ID only).
    Now creates a JSON file in client's storage.
    """
    session_id = existing_id if existing_id else str(uuid.uuid4())
    if lazy:
        return session_id
        
    if not user_id or not client_id: return None
    
    try:
        user_chat_dir = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id)
        os.makedirs(user_chat_dir, exist_ok=True)
        
        file_path = os.path.join(user_chat_dir, f"{session_id}.json")
        if os.path.exists(file_path): return session_id # Already exists
        
        session_data = {
            "id": session_id,
            "user_id": user_id,
            "client_id": client_id,
            "title": title,
            "created_at": datetime.now().isoformat(),
            "messages": []
        }
        
        with open(file_path, 'w') as f:
            json.dump(session_data, f)
            
        return session_id
    except Exception as e:
        print(f"Error creating file-based session: {e}")
        return None

def ensure_session_exists(session_id, user_id, client_id, title="New Chat"):
    """
    Ensures a session exists in the filesystem.
    """
    return create_session(user_id, title, existing_id=session_id, lazy=False, client_id=client_id)

def update_session_title(session_id, user_id, client_id, new_title):
    """
    Updates session title atomically to prevent data loss.
    Uses temp file + rename for atomic write operation.
    """
    try:
        file_path = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id, f"{session_id}.json")
        if not os.path.exists(file_path): 
            return False
        
        # Read current data
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        # Update in memory
        data["title"] = new_title
        
        # Write atomically using temp file + rename
        temp_path = file_path + ".tmp"
        try:
            with open(temp_path, 'w') as f:
                json.dump(data, f, indent=2)
            
            # Atomic rename (safer than truncate)
            os.replace(temp_path, file_path)
            return True
            
        finally:
            # Clean up temp file if it still exists
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
                    
    except json.JSONDecodeError as e:
        print(f"Invalid JSON in session file {session_id}: {e}")
        return False
    except IOError as e:
        print(f"File I/O error updating session {session_id}: {e}")
        return False
    except Exception as e:
        print(f"Error updating session title for {session_id}: {e}")
        return False


def get_sessions(user_id, client_id):
    try:
        user_chat_dir = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id)
        if not os.path.exists(user_chat_dir): return []
        
        sessions = []
        for filename in os.listdir(user_chat_dir):
            if filename.endswith(".json"):
                path = os.path.join(user_chat_dir, filename)
                try:
                    with open(path, 'r') as f:
                        data = json.load(f)
                        sessions.append({
                            "id": data["id"],
                            "title": data["title"],
                            "date": data["created_at"]
                        })
                except: continue
        
        # Sort by date descending
        sessions.sort(key=lambda x: x["date"], reverse=True)
        return sessions
    except Exception:
        return []


def delete_session(session_id, user_id, client_id):
    try:
        file_path = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id, f"{session_id}.json")
        if os.path.exists(file_path):
            size = os.path.getsize(file_path)
            os.remove(file_path)
            
            # Update client storage total (subtract)
            with get_db_context() as conn:
                c = conn.cursor()
                c.execute("UPDATE clients SET storage_used_bytes = GREATEST(0, storage_used_bytes - %s) WHERE id = %s", (size, client_id))
                conn.commit()
            return True
    except Exception:
        pass
    return False


def add_message(session_id, user_id, client_id, role, content):
    try:
        file_path = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id, f"{session_id}.json")
        if not os.path.exists(file_path): return False
        
        # 1. Enforce Chat Limit (20MB)
        # Check current size of user's chat folder
        user_chat_dir = os.path.dirname(file_path)
        total_chat_size = 0
        for f in os.scandir(user_chat_dir):
            if f.is_file(): total_chat_size += f.stat().st_size
        
        new_msg_proxy_size = len(content.encode('utf-8'))
        if (total_chat_size + new_msg_proxy_size) > (MAX_CHAT_STORAGE_MB * 1024 * 1024):
            return False # Limit reached
            
        with open(file_path, 'r+') as f:
            data = json.load(f)
            new_msg = {
                "role": role,
                "content": content,
                "created_at": datetime.now().isoformat()
            }
            data["messages"].append(new_msg)
            
            # Calculate size change
            old_size = f.tell()
            f.seek(0)
            json.dump(data, f)
            new_size = f.tell()
            f.truncate()
            
            size_diff = new_size - old_size
            
            # Update client total storage in DB
            if size_diff > 0:
                with get_db_context() as conn:
                    c = conn.cursor()
                    c.execute("UPDATE clients SET storage_used_bytes = storage_used_bytes + %s WHERE id = %s", (size_diff, client_id))
                    conn.commit()
                    
        return True
    except Exception as e:
        print(f"Error adding message to file: {e}")
        return False

def get_user_scope(user_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # Get role scope
            c.execute("""
                SELECT r.department_scope 
                FROM users u 
                LEFT JOIN roles r ON u.role_id = r.id 
                WHERE u.id = %s
            """, (user_id,))
            row = c.fetchone()
            if not row: return [] 
            return row[0] or [] 
    except Exception:
        return []



def get_chat_history(session_id, user_id, client_id, limit=6):
    try:
        file_path = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id, f"{session_id}.json")
        if not os.path.exists(file_path): return []
        
        with open(file_path, 'r') as f:
            data = json.load(f)
            messages = data.get("messages", [])
            # Return last N messages, mapped to expected format
            history = [{"role": m["role"], "content": m["content"]} for m in messages[-limit:]]
            return history
    except Exception:
        return []


def get_all_messages(session_id, user_id, client_id):
    try:
        file_path = os.path.join(CHAT_STORAGE_DIR, client_id, "chats", user_id, f"{session_id}.json")
        if not os.path.exists(file_path): return []
        
        with open(file_path, 'r') as f:
            data = json.load(f)
            messages = data.get("messages", [])
            return [{"sender": "user" if m["role"] == "user" else "bot", "text": m["content"]} for m in messages]
    except Exception:
        return []


# ==========================================
# 9. DASHBOARD STATS
# ==========================================

def get_global_stats():
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            # 1. Active Users (Last 24h)
            c.execute("SELECT COUNT(*) FROM users WHERE last_active > %s", (datetime.utcnow() - timedelta(hours=24),))
            active_24h = c.fetchone()[0]

            # 2. Total Messages (Querying Audit Logs instead of messages table)
            c.execute("SELECT COUNT(*) FROM audit_logs WHERE action = 'CHAT_QUERY'")
            total_msgs = c.fetchone()[0]

            # 3. Revenue MRR (Simple calculation: Standard=$500, Enterprise=$2000)
            c.execute("SELECT plan_tier, COUNT(*) FROM clients WHERE is_active = TRUE GROUP BY plan_tier")
            rows = c.fetchall()
            revenue = 0
            for tier, count in rows:
                if tier == 'enterprise': revenue += 2000 * count
                else: revenue += 500 * count # Standard default

            return {
                "active_users_24h": active_24h,
                "total_messages": total_msgs,
                "mrr": revenue
            }
    except Exception:
        return {"active_users_24h": 0, "total_messages": 0, "mrr": 0}

def get_revenue_analytics(days=7):
    """
    Returns a list of values representing revenue/usage intensity over the last N days.
    For visualization, we map query volume to revenue units.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            # Get message counts per day for the last N days (from Audit Logs)
            c.execute("""
                SELECT DATE(created_at) as day, COUNT(*) 
                FROM audit_logs 
                WHERE action = 'CHAT_QUERY' AND created_at > NOW() - INTERVAL '%s days'
                GROUP BY day 
                ORDER BY day ASC
            """, (days,))
            
            rows = c.fetchall()
            
            # Create a dict for easy lookup
            data_map = {str(r[0]): r[1] for r in rows}
            
            # Generate the list for the last N days (filling 0s for missing days)
            result = []
            today = datetime.utcnow().date()
            for i in range(days):
                d = today - timedelta(days=days-1-i)
                date_str = str(d)
                count = data_map.get(date_str, 0)
                
                # Transform count to a pseudo-revenue scale (e.g., 1 query = $0.05 value realized)
                # This is for the visualization bars
                # Normalize to height percentage (approximation)
                result.append(count)
                
            return result
    except Exception:
        return [0] * days

def get_historical_revenue(days_ago=30):
    """
    Calculate historical MRR from N days ago by checking client records.
    Returns the revenue at that point in time.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            
            # Get clients that were active N days ago
            # We'll use created_at to determine if client existed then
            target_date = datetime.utcnow() - timedelta(days=days_ago)
            
            c.execute("""
                SELECT plan_tier, COUNT(*)
                FROM clients 
                WHERE created_at <= %s 
                  AND (deleted_at IS NULL OR deleted_at > %s)
                GROUP BY plan_tier
            """, (target_date, target_date))
            
            rows = c.fetchall()
            revenue = 0
            for tier, count in rows:
                if tier == 'enterprise':
                    revenue += 2000 * count
                else:
                    revenue += 500 * count  # Standard default
            
            return revenue
    except Exception as e:
        print(f"Error getting historical revenue: {e}")
        return 0

def get_recent_superadmin_activity(limit=10):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # Login Logs
            c.execute("""
                SELECT u.username, l.ip_address, l.device_info, l.login_time
                FROM login_logs l
                JOIN users u ON l.user_id = u.id
                ORDER BY l.login_time DESC
                LIMIT %s
            """, (limit,))
            
            return [{
                "query": "Login Event",
                "model": "Auth",
                "user": r[0],
                "latency": "--",
                "status": "success",
                "time": r[3].strftime("%H:%M") if r[3].date() == datetime.utcnow().date() else r[3].strftime("%b %d")
            } for r in c.fetchall()]
    except Exception:
        return []

def get_recent_client_activity(client_id, limit=10):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # Get CHAT_QUERY Audit Logs for this Client
            c.execute("""
                SELECT a.details, u.username, a.created_at
                FROM audit_logs a
                JOIN users u ON a.user_id = u.id
                WHERE a.client_id = %s AND a.action = 'CHAT_QUERY'
                ORDER BY a.created_at DESC
                LIMIT %s
            """, (client_id, limit))
            
            results = []
            for r in c.fetchall():
                details = json.loads(r[0]) if isinstance(r[0], str) else (r[0] or {})
                preview = details.get("preview", "Chat Query")
                # Check for CHAT_RESPONSE for the same entity_id (sid) to get latency
                # but for now, we can just show the latency if it's in the query details or 
                # keep it N/A if query details don't have it.
                # Actually, the CHAT_QUERY won't have latency. Only CHAT_RESPONSE will.
                # So we can query for the paired response latency.
                
                results.append({
                    "id": "msg",
                    "query": preview,
                    "model": "RAG", 
                    "user": r[1],
                    "latency": details.get("latency", "N/A"), 
                    "status": "success",
                    "time": r[2].strftime("%H:%M") if r[2].date() == datetime.utcnow().date() else r[2].strftime("%b %d")
                })
            return results
    except Exception as e:
        print(f"Error in get_recent_client_activity: {e}")
        return []

def get_client_token_usage(client_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # Input Tokens (via CHAT_QUERY audit logs)
            c.execute("""
                SELECT details
                FROM audit_logs 
                WHERE client_id = %s AND action = 'CHAT_QUERY'
            """, (client_id,))
            input_tokens = 0
            for r in c.fetchall():
                det = json.loads(r[0]) if isinstance(r[0], str) else (r[0] or {})
                input_tokens += det.get("tokens", 0)
            
            # Output Tokens (via CHAT_RESPONSE audit logs)
            c.execute("""
                SELECT details
                FROM audit_logs 
                WHERE client_id = %s AND action = 'CHAT_RESPONSE'
            """, (client_id,))
            output_tokens = 0
            for r in c.fetchall():
                det = json.loads(r[0]) if isinstance(r[0], str) else (r[0] or {})
                output_tokens += det.get("tokens", 0)

            return {
                "input": input_tokens,
                "output": output_tokens
            }
    except Exception:
        return {"input": 0, "output": 0}

def get_client_avg_latency(client_id, hours=None, offset_hours=0):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            query = """
                SELECT details
                FROM audit_logs 
                WHERE client_id = %s AND action = 'CHAT_RESPONSE'
            """
            params = [client_id]
            
            if hours:
                # Range: [now - offset - hours, now - offset]
                end_time = datetime.utcnow() - timedelta(hours=offset_hours)
                start_time = end_time - timedelta(hours=hours)
                query += " AND created_at > %s AND created_at <= %s"
                params.extend([start_time, end_time])
            
            c.execute(query, tuple(params))
            latencies = []
            for r in c.fetchall():
                det = json.loads(r[0]) if isinstance(r[0], str) else (r[0] or {})
                if "latency" in det:
                    latencies.append(float(det["latency"]))
            
            if not latencies: return 0.0
            return round(sum(latencies) / len(latencies), 2)
    except Exception:
        return 0.0

def get_client_latency_trend(client_id):
    """
    Returns percentage change in latency compared to yesterday.
    Positive = Slower, Negative = Faster
    """
    try:
        today_avg = get_client_avg_latency(client_id, hours=24)
        yesterday_avg = get_client_avg_latency(client_id, hours=24, offset_hours=24)
        
        if yesterday_avg == 0: return 0
        
        change = ((today_avg - yesterday_avg) / yesterday_avg) * 100
        return round(change)
    except Exception:
        return 0

def get_client_total_queries(client_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE client_id = %s AND action = 'CHAT_QUERY'
            """, (client_id,))
            return c.fetchone()[0]
    except Exception:
        return 0

def get_client_metrics(client_id):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            # Get basic details + user count
            c.execute("""
                SELECT c.name, c.plan_tier, c.storage_limit_gb, c.storage_used_bytes,
                       (SELECT COUNT(*) FROM users WHERE client_id = c.id AND is_active = TRUE) as user_count
                FROM clients c
                WHERE c.id = %s
            """, (client_id,))
            row = c.fetchone()
            
            if not row: return {}
            
            return {
                "name": row[0],
                "plan_tier": row[1],
                "storage_limit_gb": float(row[2]),
                "storage_used_bytes": row[3] or 0,
                "active_users": row[4]
            }
    except Exception as e:
        print(f"Error fetching client metrics: {e}")
        return {}

def get_role_permissions(role_id):
    """
    Get permissions for a specific role.
    Returns a list of permission strings, e.g. ['user_read', 'user_create']
    """
    if not role_id:
        return []
    
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("SELECT permissions FROM roles WHERE id = %s", (role_id,))
            row = c.fetchone()
            
            if not row or not row[0]:
                return []
            
            # Parse JSON permissions if it's a string
            permissions = row[0]
            if isinstance(permissions, str):
                import json
                permissions = json.loads(permissions)
            
            # Ensure it's a list
            if not isinstance(permissions, list):
                return []
            
            return permissions
    except Exception as e:
        print(f"Error in get_role_permissions: {e}")
        return []

def get_user_scope(user_id):
    """
    Returns list of department IDs that a user can access.
    Based on the user's role's department_scope.
    """
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT r.department_scope 
                FROM users u
                LEFT JOIN roles r ON u.role_id = r.id
                WHERE u.id = %s
            """, (user_id,))
            row = c.fetchone()
            
            if row and row[0]:
                scope = row[0]
                # Handle JSON string or list
                if isinstance(scope, str):
                    try:
                        scope = json.loads(scope)
                    except:
                        pass
                return scope if isinstance(scope, list) else []
            
            # Default: no department access (only global)
            return []
    except Exception as e:
        print(f"Error getting user scope: {e}")
        return []

def log_audit_event(user_id, client_id, action, entity_type, entity_id, details=None, ip_address=None):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            audit_id = str(uuid.uuid4())
            c.execute("""
                INSERT INTO audit_logs (id, user_id, client_id, action, entity_type, entity_id, details, ip_address, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (audit_id, user_id, client_id, action, entity_type, entity_id, json.dumps(details) if details else None, ip_address, datetime.utcnow()))
            conn.commit()
    except Exception as e:
        print(f"Failed to log audit event: {e}")

def get_audit_logs(client_id=None, page=1, page_size=20):
    try:
        with get_db_context() as conn:
            c = conn.cursor()
            offset = (page - 1) * page_size
            
            # Base Query with Window Function for Total Count
            query = """
                SELECT a.id, a.action, a.entity_type, a.entity_id, a.details, a.ip_address, a.created_at, u.username, c.name as client_name,
                       COUNT(*) OVER() as total_count
                FROM audit_logs a
                LEFT JOIN users u ON a.user_id = u.id
                LEFT JOIN clients c ON a.client_id = c.id
                WHERE 1=1
            """
            params = []

            if client_id:
                query += " AND a.client_id = %s"
                params.append(client_id)
            
            # Retention Policy: Default to 90 days for system logs (NULL client)
            query += " AND a.created_at >= NOW() - (COALESCE(c.audit_retention_days, 90) * INTERVAL '1 day')"
            
            query += " ORDER BY a.created_at DESC LIMIT %s OFFSET %s"
            params.append(page_size)
            params.append(offset)

            c.execute(query, tuple(params))
            
            logs = []
            total = 0
            
            columns = [desc[0] for desc in c.description]
            for row in c.fetchall():
                log = dict(zip(columns, row))
                total = log.pop('total_count', 0) # Remove from item, use for metadata
                
                # Parse JSON details if string
                if isinstance(log.get('details'), str):
                    try:
                        log['details'] = json.loads(log['details'])
                    except: pass
                
                # Format Date
                if log.get('created_at'):
                    log['created_at'] = str(log['created_at'])
                    
                logs.append(log)
                
            return {
                "data": logs,
                "meta": {
                    "total": total,
                    "page": page,
                    "page_size": page_size,
                    "last_page": (total + page_size - 1) // page_size if page_size > 0 else 1
                }
            }
    except Exception as e:
        print(f"Error fetching audit logs: {e}")
        return {"data": [], "meta": {"total": 0, "page": 1, "last_page": 1}}
        print(f"Audit log error: {e}")
        return []