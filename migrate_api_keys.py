import sys
import os

# Ensure project root is in path
sys.path.append(os.getcwd())

try:
    import src.database.connection as db
    print("DB Module Loaded")
    
    with db.get_connection() as conn:
        with conn.cursor() as c:
            print("Executing Migration...")
            c.execute("ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS department_id TEXT")
            conn.commit()
            print("Migration Successful: Added department_id column to api_keys.")
except Exception as e:
    print(f"Migration Failed: {e}")
    # Print sys.path to help debug if it fails
    import sys
    print(sys.path)
