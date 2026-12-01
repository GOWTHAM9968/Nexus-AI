"""Optional server-side PostgreSQL storage; SQLite fallback for private demo."""
import os, sqlite3
from contextlib import contextmanager
from pathlib import Path
CLOUD=os.getenv('VERCEL')=='1' or os.getenv('NEXUS_CLOUD')=='1'
URL=os.getenv('NEXUS_DATABASE_URL','').strip() if CLOUD else ''
PERSISTENT=bool(URL)
DATA=Path('/tmp/nexus_ai/web') if CLOUD else Path.home()/'AI-Career-Assistant-Data'/'web'
if not PERSISTENT: DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/'accounts.sqlite3'
class PG:
    def __init__(self,c): self.c=c
    def execute(self,sql,params=()): return self.c.execute(sql.replace('?', '%s'),params)
@contextmanager
def db():
    if PERSISTENT:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(URL,sslmode='require',connect_timeout=10,prepare_threshold=None,row_factory=dict_row) as c:
            c.execute("SET LOCAL search_path TO nexus_private")
            yield PG(c)
    else:
        c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row
        try: yield c; c.commit()
        finally: c.close()
def init():
    # PostgreSQL schema is explicitly provisioned by the operator via cloud_schema.sql.
    if PERSISTENT: return
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, salt TEXT NOT NULL, password TEXT NOT NULL, role TEXT DEFAULT '', facts TEXT DEFAULT '', job TEXT DEFAULT '', requests INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER NOT NULL, expires INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, company TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL); CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, content TEXT NOT NULL, created INTEGER NOT NULL);''')

    with db() as c:
        c.executescript("CREATE TABLE IF NOT EXISTS daily_usage(day TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0); CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, content TEXT NOT NULL, created INTEGER NOT NULL);")
