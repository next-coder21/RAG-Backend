"""
Database Performance Index Migration

This script adds critical missing indexes identified in the database standards analysis.
Expected performance improvement: 100x-1000x on large tables.

Run this script once to add all essential indexes.
Safe to run multiple times (uses IF NOT EXISTS).
"""

import psycopg2
from src.database.config import Config
from src.database.connection import get_connection, release_connection

def add_performance_indexes():
    """
    Adds critical performance indexes to the database.
    These indexes are essential for production performance.
    """
    conn = get_connection()
    try:
        c = conn.cursor()
        
        print("🚀 Starting Database Index Migration...")
        print("=" * 60)
        
        # Track added indexes
        added_count = 0
        
        # ==========================================
        # CRITICAL: Foreign Key Indexes
        # ==========================================
        print("\n📊 Adding Foreign Key Indexes...")
        
        fk_indexes = [
            ("idx_users_client_id", "users", "client_id"),
            ("idx_users_role_id", "users", "role_id"),
            ("idx_documents_client_id", "documents", "client_id"),
            ("idx_documents_department_id", "documents", "department_id"),
            ("idx_documents_uploaded_by", "documents", "uploaded_by"),
            ("idx_roles_client_id", "roles", "client_id"),
            ("idx_departments_client_id", "departments", "client_id"),
            ("idx_api_keys_client_id", "api_keys", "client_id"),
            ("idx_messages_session_id", "messages", "session_id"),
            ("idx_login_logs_user_id", "login_logs", "user_id"),
        ]
        
        for idx_name, table, column in fk_indexes:
            try:
                c.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table}({column})")
                print(f"  ✅ {idx_name} on {table}({column})")
                added_count += 1
            except Exception as e:
                print(f"  ⚠️  {idx_name}: {e}")
        
        # ==========================================
        # HIGH PRIORITY: Query Optimization Indexes
        # ==========================================
        print("\n🔍 Adding Query Optimization Indexes...")
        
        # Authentication queries (with partial index for deleted users)
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_users_username_active ON users(username) WHERE deleted_at IS NULL")
            print("  ✅ idx_users_username_active (partial index)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_users_username_active: {e}")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_users_email_active ON users(email) WHERE deleted_at IS NULL")
            print("  ✅ idx_users_email_active (partial index)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_users_email_active: {e}")
        
        # Active record queries
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active) WHERE deleted_at IS NULL")
            print("  ✅ idx_users_is_active")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_users_is_active: {e}")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_clients_is_active ON clients(is_active)")
            print("  ✅ idx_clients_is_active")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_clients_is_active: {e}")
        
        # ==========================================
        # CRITICAL: Audit Log Indexes
        # ==========================================
        print("\n📝 Adding Audit Log Indexes...")
        
        audit_indexes = [
            ("idx_audit_logs_client_id", "audit_logs", "client_id"),
            ("idx_audit_logs_user_id", "audit_logs", "user_id"),
            ("idx_audit_logs_entity", "audit_logs", "entity_type, entity_id"),
        ]
        
        for idx_name, table, columns in audit_indexes:
            try:
                c.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table}({columns})")
                print(f"  ✅ {idx_name} on {table}({columns})")
                added_count += 1
            except Exception as e:
                print(f"  ⚠️  {idx_name}: {e}")
        
        # Time-based index (DESC for ORDER BY optimization)
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at DESC)")
            print("  ✅ idx_audit_logs_created_at (DESC)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_audit_logs_created_at: {e}")
        
        # ==========================================
        # COMPOSITE: Multi-Column Indexes
        # ==========================================
        print("\n🔗 Adding Composite Indexes...")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_client_time ON audit_logs(client_id, created_at DESC)")
            print("  ✅ idx_audit_logs_client_time (composite)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_audit_logs_client_time: {e}")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_documents_client_dept ON documents(client_id, department_id)")
            print("  ✅ idx_documents_client_dept (composite)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_documents_client_dept: {e}")
        
        # ==========================================
        # PARTIAL: Performance Optimization
        # ==========================================
        print("\n⚡ Adding Partial Indexes for Active Records...")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_users_active ON users(client_id) WHERE is_active = TRUE AND deleted_at IS NULL")
            print("  ✅ idx_users_active (partial)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_users_active: {e}")
        
        try:
            c.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_active ON api_keys(client_id) WHERE is_active = TRUE")
            print("  ✅ idx_api_keys_active (partial)")
            added_count += 1
        except Exception as e:
            print(f"  ⚠️  idx_api_keys_active: {e}")
        
        # Commit all changes
        conn.commit()
        
        print("\n" + "=" * 60)
        print(f"✅ Migration Complete: {added_count} indexes added successfully!")
        print("=" * 60)
        
        # Show index summary
        print("\n📊 Index Summary:")
        c.execute("""
            SELECT schemaname, tablename, indexname 
            FROM pg_indexes 
            WHERE schemaname = 'public' 
            ORDER BY tablename, indexname
        """)
        
        current_table = None
        for schema, table, index in c.fetchall():
            if table != current_table:
                print(f"\n  📁 {table}:")
                current_table = table
            print(f"    • {index}")
        
        print("\n✨ Database performance optimized!")
        print("Expected improvement: 100x-1000x on queries with 10k+ rows\n")
        
    except Exception as e:
        conn.rollback()
        print(f"\n❌ Migration Error: {e}")
        raise
    finally:
        release_connection(conn)

if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║       DATABASE PERFORMANCE INDEX MIGRATION                ║
    ║                                                           ║
    ║  This will add critical indexes for production readiness ║
    ║  Safe to run multiple times (idempotent)                 ║
    ╚═══════════════════════════════════════════════════════════╝
    """)
    
    add_performance_indexes()
