import psycopg2
from psycopg2 import pool
from src.database.config import Config

# 1. Define variable explicitly first
connection_pool = None

# 2. Initialize Connection Pool
try:
    connection_pool = psycopg2.pool.SimpleConnectionPool(
        1,  # Min connections
        20, # Max connections
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        database=Config.DB_NAME
    )
    if connection_pool:
        print("✅ Database Connection Pool Created")
except Exception as e:
    # 3. Print a clear error if auth fails
    print(f"\n❌ DB Connection Error: {e}")
    print("⚠️  CHECK YOUR .env FILE: Ensure DB_PASSWORD is correct.\n")

def get_connection():
    """Retrieves a connection from the pool."""
    # 4. Safety check
    if not connection_pool:
        print("❌ Error: Attempted to get connection, but Pool is down.")
        return None
        
    try:
        return connection_pool.getconn()
    except Exception as e:
        print(f"Error getting connection: {e}")
        return None

def release_connection(conn):
    """Returns the connection to the pool."""
    if conn and connection_pool:
        connection_pool.putconn(conn)

from contextlib import contextmanager

@contextmanager
def get_db_context():
    """
    Context manager for handling usage of a database connection from the pool.
    Ensures safe release even if exceptions occur.
    Usage:
        with get_db_context() as conn:
            c = conn.cursor()
            c.execute(...)
            conn.commit()
    """
    conn = get_connection()
    if not conn:
        raise Exception("Failed to acquire database connection from pool.")
    try:
        yield conn
    finally:
        release_connection(conn)
