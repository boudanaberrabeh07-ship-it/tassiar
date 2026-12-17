from pathlib import Path
import os, sqlite3
DB_PATH=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"TASSIAR"/"tassiar.db"
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS tenants(id INTEGER PRIMARY KEY,name TEXT NOT NULL,code TEXT UNIQUE NOT NULL,currency TEXT NOT NULL DEFAULT 'DZD',active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),username TEXT NOT NULL,full_name TEXT NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'manager',active INTEGER NOT NULL DEFAULT 1,UNIQUE(tenant_id,username));
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),sku TEXT NOT NULL,barcode TEXT,name TEXT NOT NULL,purchase_price INTEGER NOT NULL DEFAULT 0 CHECK(purchase_price>=0),sale_price INTEGER NOT NULL DEFAULT 0 CHECK(sale_price>=0),wholesale_price INTEGER NOT NULL DEFAULT 0 CHECK(wholesale_price>=0),quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0),min_quantity INTEGER NOT NULL DEFAULT 0 CHECK(min_quantity>=0),created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,sku),UNIQUE(tenant_id,barcode));
CREATE INDEX IF NOT EXISTS idx_products_tenant_name ON products(tenant_id,name);
CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),invoice_no TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),subtotal INTEGER NOT NULL,discount INTEGER NOT NULL DEFAULT 0,total INTEGER NOT NULL,paid INTEGER NOT NULL,change_amount INTEGER NOT NULL DEFAULT 0,payment_method TEXT NOT NULL DEFAULT 'نقدي',status TEXT NOT NULL DEFAULT 'completed',created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,invoice_no));
CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY,sale_id INTEGER NOT NULL REFERENCES sales(id),product_id INTEGER NOT NULL REFERENCES products(id),product_name TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),unit_price INTEGER NOT NULL,line_total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),product_id INTEGER NOT NULL REFERENCES products(id),user_id INTEGER REFERENCES users(id),movement_type TEXT NOT NULL,quantity_delta INTEGER NOT NULL,reason TEXT NOT NULL,reference TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),user_id INTEGER REFERENCES users(id),action TEXT NOT NULL,entity TEXT NOT NULL,entity_id TEXT,details TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
class Database:
    def __init__(self,path=None):
        self.path=Path(path) if path else DB_PATH
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c: c.executescript(SCHEMA)
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15); c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=15000")
        return c
    def is_configured(self):
        with self.connect() as c: return c.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
