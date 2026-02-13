
import os
import psycopg2

# Load environment variables manually
def load_env():
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    key, value = line.strip().split('=', 1)
                    os.environ[key] = value

load_env()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "HTI-AI")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "Admin")
DB_PORT = os.getenv("DB_PORT", "5432")

def migrate():
    print("🔹 Applying Migration: Add Audit Logs Table...")
    
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASS,
            port=DB_PORT
        )
        c = conn.cursor()

        # Create Table
        # Changed UUID to VARCHAR(36) to match users/clients schema
        c.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id VARCHAR(36) PRIMARY KEY,
                user_id VARCHAR(36) REFERENCES users(id),
                client_id VARCHAR(36) REFERENCES clients(id),
                action VARCHAR(255) NOT NULL,
                entity_type VARCHAR(50),
                entity_id VARCHAR(255),
                details JSONB,
                ip_address VARCHAR(45),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Add Indexes for Performance
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_client ON audit_logs(client_id);")
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id);")
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);")
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);")
        
        conn.commit()
        print("✅ Migration Successful: audit_logs table created.")
        
        c.close()
        conn.close()

    except Exception as e:
        print(f"❌ Migration Failed: {e}")

if __name__ == "__main__":
    migrate()
