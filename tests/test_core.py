import tempfile
import unittest
from pathlib import Path
from tassiar.database import Database
from tassiar.services import Services,BusinessError
from tassiar.backup import create_encrypted_backup,restore_encrypted_backup

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.s=Services(Database(self.root/"test.db"))
        self.assertNotEqual((self.root/"test.db").read_bytes()[:16],b"SQLite format 3\x00")
        self.s.setup_tenant("محل اختبار","TEST01","admin","مدير","StrongPass123!")
        self.user=self.s.login("TEST01","admin","StrongPass123!")
        self.s.open_cash(self.user,100)
    def tearDown(self):self.tmp.cleanup()
    def product(self,sku="P1",qty=10):
        return self.s.add_product(self.user,{"name":"منتج "+sku,"sku":sku,"barcode":sku+"-BAR","purchase_price":20,"sale_price":50,"quantity":qty})
    def test_bad_password(self):
        with self.assertRaises(BusinessError):self.s.login("TEST01","admin","wrong-password")
    def test_sale_updates_stock_and_tracks_payment(self):
        pid=self.product()
        result=self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],120)
        self.assertEqual((result["total"],result["paid"],result["change"]),(100,100,20))
        self.assertEqual(self.s.list_products(self.user)[0]["quantity"],8)
    def test_sale_credit_requires_customer(self):
        pid=self.product()
        with self.assertRaises(BusinessError):self.s.complete_sale(self.user,[{"product_id":pid,"quantity":1}],0)
        cid=self.s.add_party(self.user,"customer","زبون")
        sale=self.s.complete_sale(self.user,[{"product_id":pid,"quantity":1}],0,customer_id=cid)
        self.assertEqual(sale["due"],50)
        self.assertEqual(self.s.list_parties(self.user,"customer")[0]["balance"],50)
    def test_no_negative_stock(self):
        pid=self.product(qty=1)
        with self.assertRaises(BusinessError):self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],100)
        self.assertEqual(self.s.list_products(self.user)[0]["quantity"],1)
    def test_purchase_increases_stock_and_supplier_debt(self):
        pid=self.product(qty=0);sid=self.s.add_party(self.user,"supplier","مورد")
        p=self.s.create_purchase(self.user,[{"product_id":pid,"quantity":5,"unit_cost":30}],supplier_id=sid,paid=50)
        self.assertEqual(p["due"],100)
        self.assertEqual(self.s.list_products(self.user)[0]["quantity"],5)
        self.assertEqual(self.s.list_parties(self.user,"supplier")[0]["balance"],100)
    def test_expenses_and_profit_report(self):
        pid=self.product()
        self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],100)
        self.s.add_expense(self.user,"كراء","إيجار المحل",10)
        r=self.s.report_summary(self.user,"2000-01-01","2999-12-31")
        self.assertEqual(r["gross_profit"],60)
        self.assertEqual(r["estimated_net_profit"],50)
    def test_cash_session_reconciliation(self):
        pid=self.product()
        self.s.complete_sale(self.user,[{"product_id":pid,"quantity":1}],50)
        result=self.s.close_cash(self.user,150)
        self.assertEqual(result["difference"],0)
    def test_tenant_scope(self):
        self.s.setup_tenant("ثانية","TEST02","admin","مدير ثان","AnotherPass123!")
        self.assertEqual(self.s.list_products(self.user),[])
    def test_login_lockout_persists_after_five_failures(self):
        for _ in range(5):
            with self.assertRaises(BusinessError):self.s.login("TEST01","admin","IncorrectPass123!")
        with self.assertRaisesRegex(BusinessError,"إيقاف الدخول مؤقتاً"):
            self.s.login("TEST01","admin","StrongPass123!")
    def test_stock_adjustment_is_audited(self):
        pid=self.product(qty=5)
        self.s.adjust_stock(self.user,pid,-2,"جرد فعلي")
        self.assertEqual(self.s.list_products(self.user)[0]["quantity"],3)
        with self.assertRaises(BusinessError):self.s.adjust_stock(self.user,pid,-5,"خطأ")
    def test_role_permissions(self):
        self.s.create_user(self.user,"seller1","بائع","SellerPass123!","seller")
        seller=self.s.login("TEST01","seller1","SellerPass123!")
        with self.assertRaises(BusinessError):
            self.s.add_product(seller,{"name":"غير مسموح","sku":"NO1"})
    def test_return_restores_stock_and_reduces_profit(self):
        pid=self.product(qty=10)
        sale=self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],100)
        returned=self.s.return_sale(self.user,sale["id"],[{"product_id":pid,"quantity":1}],"منتج تالف")
        self.assertEqual(returned["total"],50)
        self.assertEqual(self.s.list_products(self.user)[0]["quantity"],9)
        report=self.s.report_summary(self.user,"2000-01-01","2999-12-31")
        self.assertEqual((report["revenue"],report["cost_of_goods"],report["gross_profit"]),(50,20,30))
    def test_plain_sqlite_database_is_migrated_to_encrypted(self):
        import sqlite3
        legacy=self.root/"legacy.db"
        with sqlite3.connect(legacy) as conn:
            conn.execute("CREATE TABLE legacy_marker(value TEXT)")
            conn.execute("INSERT INTO legacy_marker VALUES('preserved')")
            conn.execute("CREATE TABLE products(id INTEGER PRIMARY KEY,tenant_id INTEGER,sku TEXT,barcode TEXT,name TEXT,purchase_price INTEGER,sale_price INTEGER,wholesale_price INTEGER,quantity INTEGER,min_quantity INTEGER,created_at TEXT,updated_at TEXT)")
        db=Database(legacy)
        self.assertNotEqual(legacy.read_bytes()[:16],b"SQLite format 3\x00")
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT value FROM legacy_marker").fetchone()["value"],"preserved")
            columns={row["name"] for row in conn.execute("PRAGMA table_info(products)")}
            self.assertTrue({"category","unit","active"}.issubset(columns))
    def test_password_rotation_and_audit_history(self):
        self.s.change_password(self.user,"StrongPass123!","NewStrongPass456!")
        logged=self.s.login("TEST01","admin","NewStrongPass456!")
        self.assertEqual(logged["id"],self.user["id"])
        self.assertTrue(any(x["action"]=="تغيير كلمة المرور" for x in self.s.audit_history(self.user)))
    def test_return_refund_respects_invoice_discount(self):
        pid=self.product(qty=5)
        sale=self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],80,discount=20)
        returned=self.s.return_sale(self.user,sale["id"],[{"product_id":pid,"quantity":1}],"إرجاع")
        self.assertEqual(returned["total"],40)
        report=self.s.report_summary(self.user,"2000-01-01","2999-12-31")
        self.assertEqual((report["revenue"],report["gross_profit"]),(40,20))
    def test_duplicate_product_lines_are_rejected(self):
        pid=self.product()
        with self.assertRaises(BusinessError):
            self.s.complete_sale(self.user,[{"product_id":pid,"quantity":1},{"product_id":pid,"quantity":1}],100)
    def test_multi_product_return_report_does_not_duplicate_refund(self):
        p1=self.product("A1",5);p2=self.product("B1",5)
        sale=self.s.complete_sale(self.user,[{"product_id":p1,"quantity":1},{"product_id":p2,"quantity":1}],100)
        returned=self.s.return_sale(self.user,sale["id"],[{"product_id":p1,"quantity":1},{"product_id":p2,"quantity":1}],"إرجاع كامل")
        self.assertEqual(returned["total"],100)
        report=self.s.report_summary(self.user,"2000-01-01","2999-12-31")
        self.assertEqual((report["revenue"],report["cost_of_goods"],report["gross_profit"]),(0,0,0))
    def test_encrypted_backup_restore(self):
        self.product()
        backup=self.root/"backup.tassiar"
        create_encrypted_backup(self.root/"test.db",backup,"BackupPass123!",self.s.db.key)
        restored=self.root/"restored.db"
        restore_encrypted_backup(backup,restored,"BackupPass123!",self.s.db.key)
        self.assertTrue(Database(restored,key=self.s.db.key).is_configured())
        with self.assertRaises(ValueError):restore_encrypted_backup(backup,self.root/"bad.db","IncorrectPass123!",self.s.db.key)

if __name__=="__main__":unittest.main()
