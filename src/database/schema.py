import uuid
from datetime import datetime
from werkzeug.security import generate_password_hash
from src.database.config import Config
from src.database.connection import get_connection, release_connection

# ==========================================
# SEEDING DEFAULTS
# ==========================================

def create_default_admin():
    """Creates the System SuperAdmin (The owner of the SaaS)"""
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id FROM users WHERE username = %s", (Config.DEFAULT_ADMIN_USER,))
        if not c.fetchone():
            print(f"🔐 Creating Super Admin")
            user_id = str(uuid.uuid4())
            pw_hash = generate_password_hash(Config.DEFAULT_ADMIN_PASS)
            c.execute("""
                INSERT INTO users (id, username, password_hash, role, last_active, is_active) 
                VALUES (%s, %s, %s, 'superadmin', %s, TRUE)
            """, (user_id, Config.DEFAULT_ADMIN_USER, pw_hash, datetime.utcnow()))
            conn.commit()
    finally:
        release_connection(conn)

def create_default_client():
    """Ensures a Default Client exists for public/orphan users"""
    conn = get_connection()
    try:
        c = conn.cursor()
        default_name = "Default Organization"
        
        c.execute("SELECT id FROM clients WHERE name = %s", (default_name,))
        client = c.fetchone()
        
        if not client:
            print(f"🏢 Creating Default Client: {default_name}")
            client_id = str(uuid.uuid4())
            c.execute("""
                INSERT INTO clients (id, name, max_users, storage_limit_gb, storage_used_bytes, is_active, plan_tier) 
                VALUES (%s, %s, 100, 50, 0, TRUE, 'enterprise')
            """, (client_id, default_name))
            conn.commit()
            return client_id
        else:
            return client[0]
    finally:
        release_connection(conn)

# ==========================================
# INITIALIZATION & SCHEMA
# ==========================================

def init_db():
    conn = get_connection()
    try:
        c = conn.cursor()

        # 0. ENABLE AUTO-UPDATE TIMESTAMP FUNCTION (PostgreSQL)
        # This function is used by triggers to automatically update 'updated_at'
        try:
            c.execute("""
                CREATE OR REPLACE FUNCTION update_timestamp() 
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.updated_at = NOW();
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        except Exception as e:
            print(f"⚠️ Could not create Trigger Function (ignore if using SQLite): {e}")
            conn.rollback()

        # --- A. CLIENTS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                domain_prefix TEXT UNIQUE,
                contact_name TEXT,
                contact_phone TEXT,
                logo TEXT,
                audit_retention_days INTEGER DEFAULT 30,
                plan_tier TEXT DEFAULT 'standard',
                max_users INTEGER DEFAULT 5,
                storage_limit_gb INTEGER DEFAULT 1,
                storage_used_bytes BIGINT DEFAULT 0,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                deleted_at TIMESTAMP NULL,
                interface_density TEXT DEFAULT 'spacious',
                CONSTRAINT check_storage_positive CHECK (storage_used_bytes >= 0)
            )
        """)

        # MIGRATION: Ensure logo and audit_retention_days exist if table was already created
        try:
            c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS logo TEXT")
            c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS audit_retention_days INTEGER DEFAULT 30")
        except:
            pass

        # --- B. DEPARTMENTS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS departments (
                id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(client_id) REFERENCES clients(id) ON DELETE CASCADE,
                UNIQUE(client_id, name)
            )
        """)

        # --- C. ROLES TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS roles (
                id TEXT PRIMARY KEY,
                client_id TEXT, 
                name TEXT NOT NULL,
                description TEXT,
                is_system BOOLEAN DEFAULT FALSE,
                permissions JSONB DEFAULT '[]',
                department_scope JSONB DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                deleted_at TIMESTAMP NULL,
                FOREIGN KEY(client_id) REFERENCES clients(id) ON DELETE CASCADE
            )
        """)

        # --- D. USERS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                client_id TEXT,
                username TEXT UNIQUE,
                email TEXT,
                password_hash TEXT,
                role TEXT DEFAULT 'user',
                role_id TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                last_active TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                deleted_at TIMESTAMP NULL,
                FOREIGN KEY(client_id) REFERENCES clients(id) ON DELETE CASCADE,
                FOREIGN KEY(role_id) REFERENCES roles(id) ON DELETE SET NULL
            )
        """)

        # --- E. DOCUMENTS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                department_id TEXT, 
                uploaded_by TEXT,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size_bytes BIGINT,
                content_type TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                deleted_at TIMESTAMP NULL,
                FOREIGN KEY(client_id) REFERENCES clients(id) ON DELETE CASCADE,
                FOREIGN KEY(department_id) REFERENCES departments(id) ON DELETE SET NULL,
                FOREIGN KEY(uploaded_by) REFERENCES users(id) ON DELETE SET NULL
            )
        """)

        # --- F. SESSIONS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                title TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # --- G. MESSAGES TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id SERIAL PRIMARY KEY,
                session_id TEXT,
                role TEXT,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            )
        """)

        # --- H. LOGS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS login_logs (
                id SERIAL PRIMARY KEY,
                user_id TEXT,
                ip_address TEXT,
                device_info TEXT,
                login_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # --- I. AUDIT LOGS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                client_id TEXT,
                action TEXT NOT NULL,
                entity_type TEXT,
                entity_id TEXT,
                details JSONB,
                ip_address TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # --- J. API KEYS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                created_by TEXT,
                name TEXT NOT NULL,
                access_token TEXT UNIQUE NOT NULL,
                is_active BOOLEAN DEFAULT TRUE,
                usage_count INTEGER DEFAULT 0,
                last_used_at TIMESTAMP,
                department_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(client_id) REFERENCES clients(id) ON DELETE CASCADE,
                FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY(department_id) REFERENCES departments(id) ON DELETE SET NULL
            )
        """)
        
        c.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_token ON api_keys(access_token)")

        # --- K. REFRESH TOKENS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                revoked BOOLEAN DEFAULT FALSE,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        # --- L. SYSTEM SETTINGS TABLE ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS system_settings (
                key TEXT PRIMARY KEY,
                value JSONB NOT NULL,
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_system_settings_key ON system_settings(key)")

        # ==========================================
        # AUTO-MIGRATION (Applying Updates to Existing DB)
        # ==========================================
        
        # 1. Add updated_at column to all tables
        tables_with_updates = ["clients", "users", "roles", "documents", "sessions", "departments", "api_keys"]
        for t in tables_with_updates:
            c.execute(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            
            # Apply Trigger
            try:
                c.execute(f"DROP TRIGGER IF EXISTS update_{t}_modtime ON {t}")
                c.execute(f"CREATE TRIGGER update_{t}_modtime BEFORE UPDATE ON {t} FOR EACH ROW EXECUTE PROCEDURE update_timestamp()")
            except Exception as e:
                print(f"⚠️ Trigger Check Failed for {t}: {e}")
                conn.rollback()

        # 2. Add deleted_at column (Soft Delete)
        soft_delete_tables = ["clients", "roles", "documents", "users"]
        for t in soft_delete_tables:
            c.execute(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP NULL")

        # 3. Add other missing columns (From previous migrations)
        c.execute("ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS department_id TEXT")
        c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS role_id TEXT")
        c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE")
        c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS domain_prefix TEXT UNIQUE")
        c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS contact_name TEXT")
        c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS plan_tier TEXT DEFAULT 'standard'")
        c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS audit_retention_days INTEGER DEFAULT 30")
        c.execute("ALTER TABLE clients ADD COLUMN IF NOT EXISTS interface_density TEXT DEFAULT 'spacious'")

        # ==========================================
        # PERFORMANCE INDEXES
        # ==========================================
        c.execute("CREATE INDEX IF NOT EXISTS idx_users_client_id ON users(client_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_users_role_id ON users(role_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_documents_client_dept ON documents(client_id, department_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC)")
        
        conn.commit()
        c.close()
        print("✅ Database Schema Initialized & Migrated (10/10 Enterprise Standards)")

    except Exception as e:
        conn.rollback()
        print(f"❌ DB Init Error: {e}")
    finally:
        release_connection(conn)

    # Ensure default system entities exist
    create_default_client()
    create_default_admin()
    seed_system_settings()

def seed_system_settings():
    """Seeds default global system settings"""
    import json
    conn = get_connection()
    try:
        c = conn.cursor()
        settings = [
            ('maintenance_mode', False, 'Enable/disable global maintenance mode (blocks all non-admin traffic)'),
            ('maintenance_start_at', None, 'ISO timestamp for when maintenance is scheduled to start'),
            ('maintenance_end_at', None, 'ISO timestamp for when maintenance is expected to end'),
            ('maintenance_name', 'System Core Update', 'Public-facing name of the maintenance event'),
            ('maintenance_id', str(uuid.uuid4()), 'Unique deployment or maintenance session ID'),
            ('maintenance_version', 'v3.1.0', 'The target application version after maintenance'),
            ('maintenance_core_version', 'HTI-v1.5', 'The backend core engine version'),
            ('open_registration', True, 'Allow public user registration'),
            ('global_rate_limit', 1000, 'Default global API rate limit per minute'),
            ('cache_ttl', 3600, 'Default system cache TTL in seconds')
        ]
        for key, val, desc in settings:
            json_val = json.dumps(val)
            c.execute("""
                INSERT INTO system_settings (key, value, description) 
                VALUES (%s, %s, %s) 
                ON CONFLICT (key) DO NOTHING
            """, (key, json_val, desc))
        conn.commit()
    finally:
        release_connection(conn)