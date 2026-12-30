import os
import re
import sys
import glob
import psycopg2
from dotenv import load_dotenv

# The access rules in the migrations use Supabase's auth.uid(). A plain Postgres,
# such as the one in docker-compose.yml, does not have it.
AUTH_FOR_PLAIN_POSTGRES = """
CREATE SCHEMA auth;
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS 'SELECT NULL::uuid';
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE ROLE authenticated NOLOGIN;
    END IF;
END $$;
"""


def main():
    print("Loading environment variables...")
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        sys.exit("Error: DATABASE_URL not found in .env")
    # SQLAlchemy addresses name a driver (postgresql+psycopg2://), psycopg2 does not know that
    db_url = re.sub(r"^postgres(ql)?(\+\w+)?://", "postgresql://", db_url)

    print("Connecting to database...")
    try:
        conn = psycopg2.connect(db_url)
        conn.autocommit = True
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'auth'")
        if not cursor.fetchone():
            cursor.execute(AUTH_FOR_PLAIN_POSTGRES)
        
        migrations_dir = os.path.join(os.path.dirname(__file__), "..", "supabase", "migrations")
        files = sorted(glob.glob(os.path.join(migrations_dir, "*.sql")))
        
        if not files:
            sys.exit(f"No SQL files found in {migrations_dir}")
            
        print(f"Found {len(files)} migration files. Executing...")
        
        for file_path in files:
            filename = os.path.basename(file_path)
            print(f"Running {filename}...")
            with open(file_path, "r", encoding="utf-8") as f:
                sql = f.read()
                try:
                    cursor.execute(sql)
                    print(f"  [SUCCESS] {filename} executed successfully")
                except Exception as e:
                    print(f"  [ERROR] Error executing {filename}: {e}")
                    # Later files build on this one
                    sys.exit(1)
                    
        print("\nAll database migrations applied successfully! You can now start the server.")
        
    except Exception as e:
        sys.exit(f"Connection error: {e}")
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    main()
