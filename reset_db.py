import sys
import os

# Add current directory to path so imports work
sys.path.append(os.getcwd())

from src.database.connection import get_connection, release_connection

def drop_all_tables():
    print("⚠️  STARTING DATABASE RESET ⚠️")
    conn = get_connection()
    try:
        c = conn.cursor()
        # Order matters less with CASCADE, but good to be thorough
        tables = [
            "audit_logs", 
            "login_logs", 
            "messages", 
            "sessions", 
            "documents", 
            "api_keys", 
            "users", 
            "roles", 
            "departments", 
            "clients"
        ]
        
        for table in tables:
            print(f"🔥 Dropping table: {table}")
            c.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
            
        conn.commit()
        print("✅ All tables dropped successfully.")
    except Exception as e:
        conn.rollback()
        print(f"❌ Error dropping tables: {e}")
    finally:
        release_connection(conn)

if __name__ == "__main__":
    drop_all_tables()
