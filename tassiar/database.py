from pathlib import Path
import os
import tempfile
import sqlcipher3.dbapi2 as sqlite3
from .key_store import load_or_create_key, store_key
DB_PATH=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"TASSIAR"/"tassiar.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants(id INTEGER PRIMARY KEY,name TEXT NOT NULL,code TEXT NOT NULL UNIQUE,currency TEXT NOT NULL DEFAULT 'DZD',active INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),username TEXT NOT NULL,full_name TEXT NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'manager' CHECK(role IN ('manager','seller','stock','accountant')),active INTEGER NOT NULL DEFAULT 1,failed_attempts INTEGER NOT NULL DEFAULT 0,locked_until TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,username));
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),sku TEXT NOT NULL,barcode TEXT,name TEXT NOT NULL,category TEXT NOT NULL DEFAULT '',unit TEXT NOT NULL DEFAULT 'قطعة',purchase_price INTEGER NOT NULL DEFAULT 0 CHECK(purchase_price>=0),sale_price INTEGER NOT NULL DEFAULT 0 CHECK(sale_price>=0),wholesale_price INTEGER NOT NULL DEFAULT 0 CHECK(wholesale_price>=0),quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0),min_quantity INTEGER NOT NULL DEFAULT 0 CHECK(min_quantity>=0),active INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,sku),UNIQUE(tenant_id,barcode));
CREATE INDEX IF NOT EXISTS idx_products_tenant_name ON products(tenant_id,name);
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),name TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',opening_balance INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),name TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',opening_balance INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),invoice_no TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),customer_id INTEGER REFERENCES customers(id),subtotal INTEGER NOT NULL,discount INTEGER NOT NULL DEFAULT 0,total INTEGER NOT NULL,paid INTEGER NOT NULL DEFAULT 0,change_amount INTEGER NOT NULL DEFAULT 0,payment_method TEXT NOT NULL DEFAULT 'نقدي',status TEXT NOT NULL DEFAULT 'completed',created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,invoice_no));
CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY,sale_id INTEGER NOT NULL REFERENCES sales(id),product_id INTEGER NOT NULL REFERENCES products(id),product_name TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),unit_price INTEGER NOT NULL,unit_cost INTEGER NOT NULL DEFAULT 0,line_total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sale_payments(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),sale_id INTEGER NOT NULL REFERENCES sales(id),amount INTEGER NOT NULL CHECK(amount>0),method TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS purchases(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),purchase_no TEXT NOT NULL,supplier_id INTEGER REFERENCES suppliers(id),user_id INTEGER NOT NULL REFERENCES users(id),subtotal INTEGER NOT NULL,discount INTEGER NOT NULL DEFAULT 0,total INTEGER NOT NULL,paid INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT 'received',created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tenant_id,purchase_no));
CREATE TABLE IF NOT EXISTS purchase_items(id INTEGER PRIMARY KEY,purchase_id INTEGER NOT NULL REFERENCES purchases(id),product_id INTEGER NOT NULL REFERENCES products(id),product_name TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),unit_cost INTEGER NOT NULL,line_total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),user_id INTEGER NOT NULL REFERENCES users(id),category TEXT NOT NULL,description TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),payment_method TEXT NOT NULL DEFAULT 'نقدي',expense_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),product_id INTEGER NOT NULL REFERENCES products(id),user_id INTEGER REFERENCES users(id),movement_type TEXT NOT NULL,quantity_delta INTEGER NOT NULL,reason TEXT NOT NULL,reference TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS cash_sessions(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),user_id INTEGER NOT NULL REFERENCES users(id),opening_amount INTEGER NOT NULL CHECK(opening_amount>=0),closing_amount INTEGER,expected_amount INTEGER,difference INTEGER,status TEXT NOT NULL DEFAULT 'open',opened_at TEXT DEFAULT CURRENT_TIMESTAMP,closed_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_open_cashier ON cash_sessions(tenant_id,user_id) WHERE status='open';
CREATE TABLE IF NOT EXISTS cash_transactions(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),session_id INTEGER REFERENCES cash_sessions(id),user_id INTEGER NOT NULL REFERENCES users(id),direction TEXT NOT NULL CHECK(direction IN ('in','out')),category TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),reference TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS customer_ledger(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),customer_id INTEGER NOT NULL REFERENCES customers(id),user_id INTEGER REFERENCES users(id),direction TEXT NOT NULL CHECK(direction IN ('debit','credit')),amount INTEGER NOT NULL CHECK(amount>0),description TEXT NOT NULL,reference TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS supplier_ledger(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),supplier_id INTEGER NOT NULL REFERENCES suppliers(id),user_id INTEGER REFERENCES users(id),direction TEXT NOT NULL CHECK(direction IN ('debit','credit')),amount INTEGER NOT NULL CHECK(amount>0),description TEXT NOT NULL,reference TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS stock_returns(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),sale_id INTEGER NOT NULL REFERENCES sales(id),user_id INTEGER NOT NULL REFERENCES users(id),reason TEXT NOT NULL,total INTEGER NOT NULL,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS stock_return_items(id INTEGER PRIMARY KEY,return_id INTEGER NOT NULL REFERENCES stock_returns(id),product_id INTEGER NOT NULL REFERENCES products(id),quantity INTEGER NOT NULL,unit_price INTEGER NOT NULL,unit_cost INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY,tenant_id INTEGER NOT NULL REFERENCES tenants(id),user_id INTEGER REFERENCES users(id),action TEXT NOT NULL,entity TEXT NOT NULL,entity_id TEXT,details TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(tenant_id,created_at);
CREATE INDEX IF NOT EXISTS idx_audit_tenant_date ON audit_logs(tenant_id,created_at);
"""
class Database:
    def __init__(self,path=None,key=None):
        self.path=Path(path) if path else DB_PATH
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.key_path=self.path.with_suffix(self.path.suffix+".key")
        magic=b""
        if self.path.exists():
            with self.path.open("rb") as stream:magic=stream.read(16)
        legacy=magic==b"SQLite format 3\x00"
        if key is not None:
            self.key=key
            if not self.key_path.exists():store_key(self.key_path,self.key)
        else:self.key=load_or_create_key(self.key_path,self.path.exists() and not legacy)
        if legacy:
            self._encrypt_legacy_database()
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)
    def _encrypt_legacy_database(self):
        fd,name=tempfile.mkstemp(suffix=".encrypted",dir=self.path.parent);os.close(fd)
        target=Path(name)
        legacy=self.path.with_suffix(self.path.suffix+".legacy")
        try:
            with sqlite3.connect(str(self.path)) as source:
                source.execute("ATTACH DATABASE ? AS encrypted KEY \"x'"+self.key.hex()+"'\"",(str(target),))
                source.execute("SELECT sqlcipher_export('encrypted')")
                source.execute("DETACH DATABASE encrypted")
            with sqlite3.connect(str(target)) as destination:
                destination.execute("PRAGMA key = \"x'"+self.key.hex()+"'\"")
                destination.execute("PRAGMA cipher_compatibility=4")
                if destination.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                    raise RuntimeError("تعذر تشفير قاعدة البيانات القديمة.")
            os.replace(self.path,legacy)
            try:os.replace(target,self.path)
            except Exception:
                os.replace(legacy,self.path)
                raise
            legacy.unlink(missing_ok=True)
        finally:target.unlink(missing_ok=True)
    def _migrate(self,conn):
        additions={"products":{"category":"TEXT NOT NULL DEFAULT ''","unit":"TEXT NOT NULL DEFAULT 'قطعة'","active":"INTEGER NOT NULL DEFAULT 1"},"sales":{"customer_id":"INTEGER REFERENCES customers(id)"},"sale_items":{"unit_cost":"INTEGER NOT NULL DEFAULT 0"},"stock_return_items":{"unit_cost":"INTEGER NOT NULL DEFAULT 0"},"users":{"failed_attempts":"INTEGER NOT NULL DEFAULT 0","locked_until":"TEXT"}}
        for table,columns in additions.items():
            present={row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name,declaration in columns.items():
                if name not in present:conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
    def connect(self):
        conn=sqlite3.connect(str(self.path),timeout=20)
        conn.execute("PRAGMA key = \"x'"+self.key.hex()+"'\"")
        conn.execute("PRAGMA cipher_compatibility=4")
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=20000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        return conn
    def is_configured(self):
        with self.connect() as conn:return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
