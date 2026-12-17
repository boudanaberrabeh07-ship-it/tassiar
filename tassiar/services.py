import re,sqlite3
from datetime import datetime
from .security import hash_password,verify_password
class BusinessError(Exception): pass
class Services:
 def __init__(self,db): self.db=db
 def setup_tenant(self,name,code,username,full_name,password):
  name,code,username=name.strip(),code.strip().upper(),username.strip()
  if not all((name,code,username,full_name.strip())): raise BusinessError("جميع الحقول مطلوبة.")
  if not re.fullmatch(r"[A-Z0-9-]{3,20}",code): raise BusinessError("رمز المؤسسة من 3 إلى 20 حرفاً أو رقماً.")
  try:
   with self.db.connect() as c:
    cur=c.execute("INSERT INTO tenants(name,code) VALUES(?,?)",(name,code)); tid=cur.lastrowid
    c.execute("INSERT INTO users(tenant_id,username,full_name,password_hash) VALUES(?,?,?,?)",(tid,username,full_name.strip(),hash_password(password)))
    self.audit(tid,None,"إنشاء مؤسسة","tenant",tid,name,c); return tid
  except sqlite3.IntegrityError as e: raise BusinessError("رمز المؤسسة أو اسم المستخدم مستخدم مسبقاً.") from e
 def login(self,code,username,password):
  with self.db.connect() as c:
   r=c.execute("SELECT u.id,u.tenant_id,u.username,u.full_name,u.password_hash,u.role,t.name tenant_name,t.currency FROM users u JOIN tenants t ON t.id=u.tenant_id WHERE t.code=? AND u.username=? AND u.active=1 AND t.active=1",(code.strip().upper(),username.strip())).fetchone()
  if not r or not verify_password(password,r["password_hash"]): raise BusinessError("بيانات الدخول غير صحيحة.")
  user=dict(r); user.pop("password_hash"); self.audit(user["tenant_id"],user["id"],"تسجيل الدخول","session",user["id"]); return user
 def audit(self,tid,uid,action,entity,eid=None,details=None,c=None):
  q="INSERT INTO audit_logs(tenant_id,user_id,action,entity,entity_id,details) VALUES(?,?,?,?,?,?)"
  args=(tid,uid,action,entity,str(eid) if eid is not None else None,details)
  if c is not None:c.execute(q,args)
  else:
   with self.db.connect() as db:db.execute(q,args)
 def add_product(self,user,d):
  if not d["name"].strip() or not d["sku"].strip(): raise BusinessError("اسم المنتج والكود الداخلي مطلوبان.")
  try:
   with self.db.connect() as c:
    cur=c.execute("INSERT INTO products(tenant_id,sku,barcode,name,purchase_price,sale_price,wholesale_price,quantity,min_quantity) VALUES(?,?,?,?,?,?,?,?,?)",(user["tenant_id"],d["sku"].strip().upper(),d.get("barcode") or None,d["name"].strip(),int(d.get("purchase_price",0)),int(d.get("sale_price",0)),int(d.get("wholesale_price",0)),int(d.get("quantity",0)),int(d.get("min_quantity",0))))
    pid=cur.lastrowid; qty=int(d.get("quantity",0))
    if qty:c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],"رصيد افتتاحي",qty,"إضافة منتج"))
    self.audit(user["tenant_id"],user["id"],"إضافة منتج","product",pid,d["name"],c); return pid
  except sqlite3.IntegrityError as e: raise BusinessError("الكود أو الباركود مستخدم مسبقاً.") from e
  except ValueError as e: raise BusinessError("الأسعار والكميات يجب أن تكون أرقاماً صحيحة.") from e
 def update_product(self,user,pid,d):
  try:
   with self.db.connect() as c:
    old=c.execute("SELECT quantity FROM products WHERE id=? AND tenant_id=?",(pid,user["tenant_id"])).fetchone()
    if not old:raise BusinessError("المنتج غير موجود.")
    qty=int(d["quantity"])
    c.execute("UPDATE products SET sku=?,barcode=?,name=?,purchase_price=?,sale_price=?,wholesale_price=?,quantity=?,min_quantity=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",(d["sku"].strip().upper(),d.get("barcode") or None,d["name"].strip(),int(d["purchase_price"]),int(d["sale_price"]),int(d.get("wholesale_price",0)),qty,int(d.get("min_quantity",0)),pid,user["tenant_id"]))
    delta=qty-old["quantity"]
    if delta:c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],"تسوية",delta,"تعديل المنتج"))
    self.audit(user["tenant_id"],user["id"],"تعديل منتج","product",pid,None,c)
  except sqlite3.IntegrityError as e:raise BusinessError("الكود أو الباركود مستخدم لمنتج آخر.") from e
  except ValueError as e:raise BusinessError("الأسعار والكميات يجب أن تكون أرقاماً صحيحة.") from e
 def list_products(self,tid,search=""):
  term="%"+search.strip()+"%"
  with self.db.connect() as c: rows=c.execute("SELECT id,sku,barcode,name,purchase_price,sale_price,wholesale_price,quantity,min_quantity FROM products WHERE tenant_id=? AND (name LIKE ? OR sku LIKE ? OR barcode LIKE ?) ORDER BY name LIMIT 500",(tid,term,term,term)).fetchall()
  return [dict(x) for x in rows]
 def get_product_by_barcode(self,tid,barcode):
  with self.db.connect() as c:r=c.execute("SELECT * FROM products WHERE tenant_id=? AND barcode=?",(tid,barcode.strip())).fetchone()
  return dict(r) if r else None
 def dashboard(self,tid):
  with self.db.connect() as c:
   p=c.execute("SELECT COUNT(*) n,COALESCE(SUM(quantity*purchase_price),0) v FROM products WHERE tenant_id=?",(tid,)).fetchone()
   low=c.execute("SELECT COUNT(*) n FROM products WHERE tenant_id=? AND quantity<=min_quantity",(tid,)).fetchone()["n"]
   s=c.execute("SELECT COUNT(*) n,COALESCE(SUM(total),0) v FROM sales WHERE tenant_id=? AND date(created_at)=date('now','localtime') AND status='completed'",(tid,)).fetchone()
  return {"products":p["n"],"stock_value":p["v"],"low_stock":low,"invoices":s["n"],"sales":s["v"]}
 def complete_sale(self,user,items,paid,discount=0):
  if not items:raise BusinessError("الفاتورة فارغة.")
  tid,uid=user["tenant_id"],user["id"]
  try:
   paid,discount=int(paid),int(discount)
   with self.db.connect() as c:
    c.execute("BEGIN IMMEDIATE"); normalized=[]; subtotal=0
    for item in items:
     pid,qty=int(item["product_id"]),int(item["quantity"])
     if qty<=0:raise BusinessError("الكمية يجب أن تكون أكبر من صفر.")
     p=c.execute("SELECT id,name,sale_price,quantity FROM products WHERE id=? AND tenant_id=?",(pid,tid)).fetchone()
     if not p:raise BusinessError("المنتج غير موجود.")
     if p["quantity"]<qty:raise BusinessError("المخزون غير كافٍ: "+p["name"])
     price=int(item.get("unit_price",p["sale_price"]))
     if price<0:raise BusinessError("السعر غير صالح.")
     line=qty*price; subtotal+=line; normalized.append((p,qty,price,line))
    total=subtotal-discount
    if discount<0 or discount>subtotal or paid<total:raise BusinessError("تحقق من التخفيض والمبلغ المدفوع.")
    invoice="TS-"+datetime.now().strftime("%Y%m%d%H%M%S%f")
    cur=c.execute("INSERT INTO sales(tenant_id,invoice_no,user_id,subtotal,discount,total,paid,change_amount) VALUES(?,?,?,?,?,?,?,?)",(tid,invoice,uid,subtotal,discount,total,total,paid-total)); sid=cur.lastrowid
    for p,qty,price,line in normalized:
     c.execute("INSERT INTO sale_items(sale_id,product_id,product_name,quantity,unit_price,line_total) VALUES(?,?,?,?,?,?)",(sid,p["id"],p["name"],qty,price,line))
     c.execute("UPDATE products SET quantity=quantity-?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",(qty,p["id"],tid))
     c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason,reference) VALUES(?,?,?,?,?,?,?)",(tid,p["id"],uid,"بيع",-qty,"فاتورة بيع",invoice))
    self.audit(tid,uid,"إتمام بيع","sale",sid,invoice,c)
    return {"id":sid,"invoice_no":invoice,"total":total,"change":paid-total}
  except ValueError as e:raise BusinessError("تحقق من صحة الكميات والمبالغ.") from e
