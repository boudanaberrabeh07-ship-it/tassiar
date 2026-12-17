import tempfile,unittest
from pathlib import Path
from tassiar.database import Database
from tassiar.services import Services,BusinessError
class CoreTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Services(Database(Path(self.tmp.name)/"test.db"))
  self.s.setup_tenant("محل اختبار","TEST01","admin","مدير","StrongPass123")
  self.user=self.s.login("TEST01","admin","StrongPass123")
 def tearDown(self):self.tmp.cleanup()
 def test_bad_password(self):
  with self.assertRaises(BusinessError):self.s.login("TEST01","admin","bad-password")
 def test_sale_updates_stock(self):
  pid=self.s.add_product(self.user,{"name":"منتج","sku":"P1","barcode":"111","purchase_price":"20","sale_price":"50","quantity":"4"})
  r=self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],100)
  self.assertEqual(r["total"],100);self.assertEqual(self.s.list_products(self.user["tenant_id"])[0]["quantity"],2)
 def test_no_negative_stock(self):
  pid=self.s.add_product(self.user,{"name":"منتج","sku":"P2","barcode":"222","sale_price":"50","quantity":"1"})
  with self.assertRaises(BusinessError):self.s.complete_sale(self.user,[{"product_id":pid,"quantity":2}],100)
  self.assertEqual(self.s.list_products(self.user["tenant_id"])[0]["quantity"],1)
 def test_tenant_scope(self):
  self.s.setup_tenant("ثانية","TEST02","admin","مدير ثان","AnotherPass123")
  self.assertEqual(self.s.list_products(self.user["tenant_id"]),[])
if __name__=="__main__":unittest.main()
