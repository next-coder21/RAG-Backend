import sys
import os

# Ensure src is in path
sys.path.append(os.getcwd())

try:
    import src.database.connection as db
    print("DB Module Loaded")
    
    with db.get_connection() as conn:
        with conn.cursor() as c:
            print("Executing Migration...")
            c.execute('ALTER TABLE departments ADD COLUMN IF NOT EXISTS description TEXT')
            conn.commit()
            print("Migration Successful: Added description column.")
except Exception as e:
    print(f"Migration Failed: {e}")
