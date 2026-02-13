import os
from dotenv import load_dotenv

# Load variables from .env file (if it exists)
load_dotenv()

class Config:
    # --- Database Configuration ---
    # We use os.getenv to look for a .env file first, 
    # but fallback to your hardcoded values if the file isn't found.
    
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_NAME = os.getenv("DB_NAME", "HTI-AI")
    DB_USER = os.getenv("DB_USER", "postgres")
    
    # Note: connection.py looks for 'DB_PASSWORD', so we map your 'DB_PASS' here
    DB_PASSWORD = os.getenv("DB_PASS", "Admin") 
    
    DB_PORT = os.getenv("DB_PORT", "5432")

    # --- User / Security Configuration ---
    DEFAULT_ADMIN_USER = os.getenv("DEFAULT_ADMIN_USER", "Admin")
    DEFAULT_ADMIN_PASS = os.getenv("DEFAULT_ADMIN_PASS", "Administrator")
    
    # 24 hours
    SESSION_TIMEOUT_HOURS = int(os.getenv("SESSION_TIMEOUT_HOURS", 24))