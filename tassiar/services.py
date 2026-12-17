import re
import sqlite3
from datetime import datetime, timedelta, timezone
from .security import hash_password, verify_password

class BusinessError(Exception):
    pass

def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)

def _money(value, label="المبلغ"):
    try: value=int(value)
    except (TypeError,ValueError): raise BusinessError(label+" يجب أن يكون رقماً صحيحاً.")
    if value<0: raise BusinessError(label+" لا يمكن أن يكون سالباً.")
    return value

class Services:
    def __init__(self,db): self.db=db

    def audit(self,tid,uid,action,entity,eid=None,details=None,conn=None):
        sql="INSERT INTO audit_logs(tenant_id,user_id,action,entity,entity_id,details) VALUES(?,?,?,?,?,?)"
        args=(tid,uid,action,entity,str(eid) if eid is not None else None,str(details)[:500] if details else None)
        if conn is not None: conn.execute(sql,args)
        else:
            with self.db.connect() as c:c.execute(sql,args)

    def setup_tenant(self,name,code,username,full_name,password):
        name=(name or "").strip();code=(code or "").strip().upper();username=(username or "").strip()
        if not all((name,code,username,(full_name or "").strip())):raise BusinessError("جميع الحقول مطلوبة.")
        if not re.fullmatch(r"[A-Z0-9-]{3,20}",code):raise BusinessError("رمز المؤسسة من 3 إلى 20 حرفاً أو رقماً.")
        try:
            password_hash=hash_password(password)
            with self.db.connect() as c:
                cur=c.execute("INSERT INTO tenants(name,code) VALUES(?,?)",(name,code));tid=cur.lastrowid
                cur=c.execute("INSERT INTO users(tenant_id,username,full_name,password_hash,role) VALUES(?,?,?,?,?)",(tid,username,(full_name or "").strip(),password_hash,"manager"))
                self.audit(tid,cur.lastrowid,"إنشاء المؤسسة","tenant",tid,name,c)
                return tid
        except sqlite3.IntegrityError as e:raise BusinessError("رمز المؤسسة أو اسم المستخدم مستخدم مسبقاً.") from e

    def login(self,code,username,password):
        code=(code or "").strip().upper();username=(username or "").strip();failure=None;user=None
        with self.db.connect() as c:
            row=c.execute("SELECT u.*,t.name tenant_name,t.currency,t.active tenant_active FROM users u JOIN tenants t ON t.id=u.tenant_id WHERE t.code=? AND u.username=?",(code,username)).fetchone()
            if not row or not row["active"] or not row["tenant_active"]:
                failure="بيانات الدخول غير صحيحة أو الحساب معطل."
            else:
                now=_now()
                if row["locked_until"]:
                    try:
                        if datetime.fromisoformat(row["locked_until"])>now:failure="تم إيقاف الدخول مؤقتاً بعد محاولات فاشلة. حاول لاحقاً."
                    except ValueError:pass
                if failure is None and not verify_password(password,row["password_hash"]):
                    attempts=row["failed_attempts"]+1
                    locked=(now+timedelta(minutes=15)).isoformat() if attempts>=5 else None
                    c.execute("UPDATE users SET failed_attempts=?,locked_until=? WHERE id=?",(attempts,locked,row["id"]))
                    failure="بيانات الدخول غير صحيحة."
                elif failure is None:
                    c.execute("UPDATE users SET failed_attempts=0,locked_until=NULL WHERE id=?",(row["id"],))
                    user={k:row[k] for k in ("id","tenant_id","username","full_name","role","tenant_name","currency")}
        if failure:raise BusinessError(failure)
        self.audit(user["tenant_id"],user["id"],"تسجيل الدخول","session",user["id"])
        return user

    def require(self,user,*roles):
        if not user or user.get("role") not in roles:raise BusinessError("ليست لديك صلاحية لتنفيذ هذه العملية.")

    def create_user(self,user,username,full_name,password,role="seller"):
        self.require(user,"manager")
        if role not in ("manager","seller","stock","accountant"):raise BusinessError("الدور غير صالح.")
        try:
            with self.db.connect() as c:
                cur=c.execute("INSERT INTO users(tenant_id,username,full_name,password_hash,role) VALUES(?,?,?,?,?)",(user["tenant_id"],username.strip(),full_name.strip(),hash_password(password),role))
                self.audit(user["tenant_id"],user["id"],"إنشاء مستخدم","user",cur.lastrowid,role,c)
                return cur.lastrowid
        except sqlite3.IntegrityError as e:raise BusinessError("اسم المستخدم موجود مسبقاً.") from e

    def list_users(self,user):
        self.require(user,"manager")
        with self.db.connect() as c:
            return [dict(r) for r in c.execute("SELECT id,username,full_name,role,active,created_at FROM users WHERE tenant_id=? ORDER BY id",(user["tenant_id"],))]

    def set_user_active(self,user,target_id,active):
        self.require(user,"manager")
        if int(target_id)==user["id"]:raise BusinessError("لا يمكنك تعطيل حسابك الحالي.")
        with self.db.connect() as c:
            cur=c.execute("UPDATE users SET active=? WHERE id=? AND tenant_id=?",(1 if active else 0,int(target_id),user["tenant_id"]))
            if not cur.rowcount:raise BusinessError("المستخدم غير موجود.")
            self.audit(user["tenant_id"],user["id"],"تغيير حالة مستخدم","user",target_id,str(bool(active)),c)

    def add_product(self,user,data):
        self.require(user,"manager","stock")
        name=(data.get("name") or "").strip();sku=(data.get("sku") or "").strip().upper()
        if not name or not sku:raise BusinessError("اسم المنتج والكود الداخلي مطلوبان.")
        vals=[_money(data.get(k,0),k) for k in ("purchase_price","sale_price","wholesale_price","quantity","min_quantity")]
        try:
            with self.db.connect() as c:
                cur=c.execute("INSERT INTO products(tenant_id,sku,barcode,name,category,unit,purchase_price,sale_price,wholesale_price,quantity,min_quantity) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (user["tenant_id"],sku,(data.get("barcode") or "").strip() or None,name,(data.get("category") or "").strip(),(data.get("unit") or "قطعة").strip(),*vals))
                pid=cur.lastrowid
                if vals[3]:c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],"رصيد افتتاحي",vals[3],"إضافة المنتج"))
                self.audit(user["tenant_id"],user["id"],"إضافة منتج","product",pid,name,c);return pid
        except sqlite3.IntegrityError as e:raise BusinessError("الكود الداخلي أو الباركود مستخدم مسبقاً.") from e

    def update_product(self,user,pid,data):
        self.require(user,"manager","stock")
        vals=[_money(data.get(k,0),k) for k in ("purchase_price","sale_price","wholesale_price","quantity","min_quantity")]
        name=(data.get("name") or "").strip();sku=(data.get("sku") or "").strip().upper()
        if not name or not sku:raise BusinessError("اسم المنتج والكود الداخلي مطلوبان.")
        with self.db.connect() as c:
            old=c.execute("SELECT quantity FROM products WHERE id=? AND tenant_id=?",(pid,user["tenant_id"])).fetchone()
            if not old:raise BusinessError("المنتج غير موجود.")
            delta=vals[3]-old["quantity"]
            if delta<0:raise BusinessError("لا تخفض المخزون من شاشة بيانات المنتج؛ استخدم تسوية المخزون مع تسجيل السبب.")
            try:
                c.execute("UPDATE products SET sku=?,barcode=?,name=?,category=?,unit=?,purchase_price=?,sale_price=?,wholesale_price=?,min_quantity=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",
                (sku,(data.get("barcode") or "").strip() or None,name,(data.get("category") or "").strip(),(data.get("unit") or "قطعة").strip(),*vals[:3],vals[4],pid,user["tenant_id"]))
                if delta:c.execute("UPDATE products SET quantity=quantity+? WHERE id=? AND tenant_id=?",(delta,pid,user["tenant_id"]))
                if delta:c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],"زيادة مخزون",delta,"تعديل بيانات المنتج"))
                self.audit(user["tenant_id"],user["id"],"تعديل منتج","product",pid,name,c)
            except sqlite3.IntegrityError as e:raise BusinessError("الكود الداخلي أو الباركود مستخدم لمنتج آخر.") from e

    def list_products(self,user,search="",limit=1000):
        term="%"+(search or "").strip()+"%"
        with self.db.connect() as c:
            rows=c.execute("SELECT id,sku,barcode,name,category,unit,purchase_price,sale_price,wholesale_price,quantity,min_quantity,active FROM products WHERE tenant_id=? AND active=1 AND (name LIKE ? OR sku LIKE ? OR barcode LIKE ? OR category LIKE ?) ORDER BY name LIMIT ?",(user["tenant_id"],term,term,term,term,min(int(limit),5000))).fetchall()
        return [dict(r) for r in rows]

    def get_product_by_barcode(self,user,barcode):
        with self.db.connect() as c:r=c.execute("SELECT * FROM products WHERE tenant_id=? AND barcode=? AND active=1",(user["tenant_id"],barcode.strip())).fetchone()
        return dict(r) if r else None

    def adjust_stock(self,user,pid,delta,reason):
        self.require(user,"manager","stock")
        delta=int(delta);reason=(reason or "").strip()
        if not delta or not reason:raise BusinessError("أدخل كمية التسوية وسببها.")
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p=c.execute("SELECT quantity FROM products WHERE id=? AND tenant_id=?",(pid,user["tenant_id"])).fetchone()
            if not p:raise BusinessError("المنتج غير موجود.")
            if p["quantity"]+delta<0:raise BusinessError("التسوية ستجعل المخزون سالباً.")
            c.execute("UPDATE products SET quantity=quantity+?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",(delta,pid,user["tenant_id"]))
            c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],"تسوية",delta,reason))
            self.audit(user["tenant_id"],user["id"],"تسوية مخزون","product",pid,reason,c)

    def add_party(self,user,kind,name,phone="",address="",opening_balance=0):
        self.require(user,"manager","accountant")
        if kind not in ("customer","supplier"):raise BusinessError("نوع الطرف غير صالح.")
        name=(name or "").strip()
        if not name:raise BusinessError("اسم الطرف مطلوب.")
        opening=_money(opening_balance,"الرصيد الافتتاحي")
        table="customers" if kind=="customer" else "suppliers"
        with self.db.connect() as c:
            cur=c.execute(f"INSERT INTO {table}(tenant_id,name,phone,address,opening_balance) VALUES(?,?,?,?,?)",(user["tenant_id"],name,phone.strip(),address.strip(),opening))
            pid=cur.lastrowid
            if opening:
                ledger="customer_ledger" if kind=="customer" else "supplier_ledger"
                direction="debit" if kind=="customer" else "credit"
                c.execute(f"INSERT INTO {ledger}(tenant_id,{kind}_id,user_id,direction,amount,description) VALUES(?,?,?,?,?,?)",(user["tenant_id"],pid,user["id"],direction,opening,"رصيد افتتاحي"))
            self.audit(user["tenant_id"],user["id"],"إضافة طرف",kind,pid,name,c)
            return pid

    def list_parties(self,user,kind,search=""):
        if kind not in ("customer","supplier"):raise BusinessError("نوع الطرف غير صالح.")
        table=kind+"s";term="%"+search.strip()+"%"
        with self.db.connect() as c:
            rows=c.execute(f"SELECT id,name,phone,address,opening_balance FROM {table} WHERE tenant_id=? AND active=1 AND (name LIKE ? OR phone LIKE ?) ORDER BY name",(user["tenant_id"],term,term)).fetchall()
            result=[]
            ledger=kind+"_ledger";key=kind+"_id"
            for r in rows:
                sign="debit" if kind=="customer" else "credit"
                sums=c.execute(f"SELECT COALESCE(SUM(CASE WHEN direction=? THEN amount ELSE -amount END),0) balance FROM {ledger} WHERE tenant_id=? AND {key}=?",(sign,user["tenant_id"],r["id"])).fetchone()
                base=sums["balance"]
                result.append({**dict(r),"balance":base})
        return result

    def complete_sale(self,user,items,paid,discount=0,customer_id=None,payment_method="نقدي"):
        self.require(user,"manager","seller")
        if not items:raise BusinessError("الفاتورة فارغة.")
        tid,uid=user["tenant_id"],user["id"];paid=_money(paid,"المبلغ المستلم");discount=_money(discount,"التخفيض")
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE");normalized=[];subtotal=0;seen_products=set()
            for item in items:
                pid,qty=int(item["product_id"]),int(item["quantity"])
                if pid in seen_products:raise BusinessError("لا تكرر المنتج في الفاتورة؛ اجمع الكمية في سطر واحد.")
                seen_products.add(pid)
                if qty<=0:raise BusinessError("الكمية يجب أن تكون أكبر من صفر.")
                p=c.execute("SELECT id,name,sale_price,purchase_price,quantity FROM products WHERE id=? AND tenant_id=? AND active=1",(pid,tid)).fetchone()
                if not p:raise BusinessError("المنتج غير موجود.")
                already=sum(x[1] for x in normalized if x[0]["id"]==pid)
                if p["quantity"]<qty+already:raise BusinessError("المخزون غير كافٍ: "+p["name"])
                price=_money(item.get("unit_price",p["sale_price"]),"سعر البيع")
                line=qty*price;subtotal+=line;normalized.append((p,qty,price,line))
            total=subtotal-discount
            if discount>subtotal:raise BusinessError("التخفيض أكبر من قيمة الفاتورة.")
            if paid>0 and not payment_method.strip():raise BusinessError("طريقة الدفع مطلوبة.")
            if paid<total and not customer_id:raise BusinessError("البيع الآجل يتطلب اختيار زبون مسجل.")
            if customer_id and not c.execute("SELECT id FROM customers WHERE id=? AND tenant_id=? AND active=1",(customer_id,tid)).fetchone():raise BusinessError("الزبون غير موجود.")
            applied=min(paid,total);change=max(0,paid-total)
            invoice="TS-"+_now().strftime("%Y%m%d%H%M%S%f")
            cur=c.execute("INSERT INTO sales(tenant_id,invoice_no,user_id,customer_id,subtotal,discount,total,paid,change_amount,payment_method) VALUES(?,?,?,?,?,?,?,?,?,?)",(tid,invoice,uid,customer_id,subtotal,discount,total,applied,change,payment_method))
            sid=cur.lastrowid
            for p,qty,price,line in normalized:
                c.execute("INSERT INTO sale_items(sale_id,product_id,product_name,quantity,unit_price,unit_cost,line_total) VALUES(?,?,?,?,?,?,?)",(sid,p["id"],p["name"],qty,price,p["purchase_price"],line))
                c.execute("UPDATE products SET quantity=quantity-?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",(qty,p["id"],tid))
                c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason,reference) VALUES(?,?,?,?,?,?,?)",(tid,p["id"],uid,"بيع",-qty,"فاتورة بيع",invoice))
            if applied:
                c.execute("INSERT INTO sale_payments(tenant_id,sale_id,amount,method,user_id) VALUES(?,?,?,?,?)",(tid,sid,applied,payment_method,uid))
                if payment_method=="نقدي":self._cash_tx(c,user,"in","مبيعات",applied,invoice)
            due=total-applied
            if due and customer_id:c.execute("INSERT INTO customer_ledger(tenant_id,customer_id,user_id,direction,amount,description,reference) VALUES(?,?,?,?,?,?,?)",(tid,customer_id,uid,"debit",due,"بيع آجل",invoice))
            self.audit(tid,uid,"إتمام بيع","sale",sid,invoice,c)
            return {"id":sid,"invoice_no":invoice,"subtotal":subtotal,"discount":discount,"total":total,"paid":applied,"due":due,"change":change}

    def _cash_tx(self,c,user,direction,category,amount,reference=None):
        if amount<=0:return
        session=c.execute("SELECT id FROM cash_sessions WHERE tenant_id=? AND user_id=? AND status='open'",(user["tenant_id"],user["id"])).fetchone()
        if not session:raise BusinessError("يجب فتح الصندوق قبل تسجيل حركة نقدية.")
        c.execute("INSERT INTO cash_transactions(tenant_id,session_id,user_id,direction,category,amount,reference) VALUES(?,?,?,?,?,?,?)",(user["tenant_id"],session["id"] if session else None,user["id"],direction,category,amount,reference))

    def create_purchase(self,user,items,supplier_id=None,paid=0,discount=0):
        self.require(user,"manager","stock","accountant")
        if not items:raise BusinessError("فاتورة الشراء فارغة.")
        tid,uid=user["tenant_id"],user["id"];paid=_money(paid);discount=_money(discount)
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE");normalized=[];subtotal=0
            if supplier_id and not c.execute("SELECT id FROM suppliers WHERE id=? AND tenant_id=? AND active=1",(supplier_id,tid)).fetchone():raise BusinessError("المورد غير موجود.")
            for item in items:
                pid,qty=int(item["product_id"]),int(item["quantity"]);cost=_money(item["unit_cost"],"سعر الشراء")
                if qty<=0:raise BusinessError("كمية الشراء يجب أن تكون أكبر من صفر.")
                p=c.execute("SELECT id,name FROM products WHERE id=? AND tenant_id=? AND active=1",(pid,tid)).fetchone()
                if not p:raise BusinessError("المنتج غير موجود.")
                line=qty*cost;subtotal+=line;normalized.append((p,qty,cost,line))
            total=subtotal-discount
            if discount>subtotal or paid>total:raise BusinessError("تحقق من التخفيض والمبلغ المدفوع.")
            if paid<total and not supplier_id:raise BusinessError("الشراء الآجل يتطلب تحديد المورد.")
            no="PO-"+_now().strftime("%Y%m%d%H%M%S%f")
            cur=c.execute("INSERT INTO purchases(tenant_id,purchase_no,supplier_id,user_id,subtotal,discount,total,paid) VALUES(?,?,?,?,?,?,?,?)",(tid,no,supplier_id,uid,subtotal,discount,total,paid));purchase_id=cur.lastrowid
            for p,qty,cost,line in normalized:
                c.execute("INSERT INTO purchase_items(purchase_id,product_id,product_name,quantity,unit_cost,line_total) VALUES(?,?,?,?,?,?)",(purchase_id,p["id"],p["name"],qty,cost,line))
                c.execute("UPDATE products SET quantity=quantity+?,purchase_price=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND tenant_id=?",(qty,cost,p["id"],tid))
                c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason,reference) VALUES(?,?,?,?,?,?,?)",(tid,p["id"],uid,"شراء",qty,"فاتورة شراء",no))
            if supplier_id:
                due=total-paid
                if due:c.execute("INSERT INTO supplier_ledger(tenant_id,supplier_id,user_id,direction,amount,description,reference) VALUES(?,?,?,?,?,?,?)",(tid,supplier_id,uid,"credit",due,"مبلغ مستحق للمورد",no))
            if paid:self._cash_tx(c,user,"out","مشتريات",paid,no)
            self.audit(tid,uid,"تسجيل شراء","purchase",purchase_id,no,c)
            return {"id":purchase_id,"purchase_no":no,"total":total,"paid":paid,"due":total-paid}

    def add_expense(self,user,category,description,amount,payment_method="نقدي"):
        self.require(user,"manager","accountant")
        amount=_money(amount,"المصروف")
        if amount<=0 or not category.strip() or not description.strip():raise BusinessError("أدخل التصنيف والوصف ومبلغاً أكبر من صفر.")
        with self.db.connect() as c:
            cur=c.execute("INSERT INTO expenses(tenant_id,user_id,category,description,amount,payment_method) VALUES(?,?,?,?,?,?)",(user["tenant_id"],user["id"],category.strip(),description.strip(),amount,payment_method))
            if payment_method=="نقدي":self._cash_tx(c,user,"out","مصروف: "+category,amount,str(cur.lastrowid))
            self.audit(user["tenant_id"],user["id"],"تسجيل مصروف","expense",cur.lastrowid,description,c)
            return cur.lastrowid

    def record_customer_payment(self,user,customer_id,amount,method="نقدي",description="تسديد دين"):
        self.require(user,"manager","accountant","seller")
        amount=_money(amount)
        if amount<=0:raise BusinessError("المبلغ يجب أن يكون أكبر من صفر.")
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT id FROM customers WHERE id=? AND tenant_id=?",(customer_id,user["tenant_id"])).fetchone():raise BusinessError("الزبون غير موجود.")
            balance=c.execute("SELECT COALESCE(SUM(CASE WHEN direction='debit' THEN amount ELSE -amount END),0) b FROM customer_ledger WHERE tenant_id=? AND customer_id=?",(user["tenant_id"],customer_id)).fetchone()["b"]
            if amount>balance:raise BusinessError("المبلغ أكبر من الدين المستحق على الزبون.")
            c.execute("INSERT INTO customer_ledger(tenant_id,customer_id,user_id,direction,amount,description) VALUES(?,?,?,?,?,?)",(user["tenant_id"],customer_id,user["id"],"credit",amount,description))
            if method=="نقدي":self._cash_tx(c,user,"in","تسديد زبون",amount,str(customer_id))
            self.audit(user["tenant_id"],user["id"],"قبض من زبون","customer",customer_id,str(amount),c)

    def record_supplier_payment(self,user,supplier_id,amount,method="نقدي",description="تسديد مورد"):
        self.require(user,"manager","accountant")
        amount=_money(amount)
        if amount<=0:raise BusinessError("المبلغ يجب أن يكون أكبر من صفر.")
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT id FROM suppliers WHERE id=? AND tenant_id=?",(supplier_id,user["tenant_id"])).fetchone():raise BusinessError("المورد غير موجود.")
            balance=c.execute("SELECT COALESCE(SUM(CASE WHEN direction='credit' THEN amount ELSE -amount END),0) b FROM supplier_ledger WHERE tenant_id=? AND supplier_id=?",(user["tenant_id"],supplier_id)).fetchone()["b"]
            if amount>balance:raise BusinessError("المبلغ أكبر من الدين المستحق للمورد.")
            c.execute("INSERT INTO supplier_ledger(tenant_id,supplier_id,user_id,direction,amount,description) VALUES(?,?,?,?,?,?)",(user["tenant_id"],supplier_id,user["id"],"debit",amount,description))
            if method=="نقدي":self._cash_tx(c,user,"out","تسديد مورد",amount,str(supplier_id))
            self.audit(user["tenant_id"],user["id"],"دفع لمورد","supplier",supplier_id,str(amount),c)

    def open_cash(self,user,opening_amount):
        self.require(user,"manager","seller")
        opening=_money(opening_amount,"رصيد افتتاح الصندوق")
        try:
            with self.db.connect() as c:
                cur=c.execute("INSERT INTO cash_sessions(tenant_id,user_id,opening_amount) VALUES(?,?,?)",(user["tenant_id"],user["id"],opening))
                self.audit(user["tenant_id"],user["id"],"فتح الصندوق","cash_session",cur.lastrowid,None,c)
                return cur.lastrowid
        except sqlite3.IntegrityError as e:raise BusinessError("لديك صندوق مفتوح بالفعل.") from e

    def close_cash(self,user,closing_amount):
        self.require(user,"manager","seller")
        closing=_money(closing_amount,"المبلغ الفعلي")
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            s=c.execute("SELECT * FROM cash_sessions WHERE tenant_id=? AND user_id=? AND status='open'",(user["tenant_id"],user["id"])).fetchone()
            if not s:raise BusinessError("لا يوجد صندوق مفتوح.")
            sums=c.execute("SELECT COALESCE(SUM(CASE WHEN direction='in' THEN amount ELSE -amount END),0) movement FROM cash_transactions WHERE session_id=?",(s["id"],)).fetchone()["movement"]
            expected=s["opening_amount"]+sums;difference=closing-expected
            c.execute("UPDATE cash_sessions SET closing_amount=?,expected_amount=?,difference=?,status='closed',closed_at=CURRENT_TIMESTAMP WHERE id=?",(closing,expected,difference,s["id"]))
            self.audit(user["tenant_id"],user["id"],"إغلاق الصندوق","cash_session",s["id"],"فرق: "+str(difference),c)
            return {"expected":expected,"closing":closing,"difference":difference}

    def return_sale(self,user,sale_id,items,reason):
        self.require(user,"manager","seller")
        if not items or not reason.strip():raise BusinessError("حدد المنتجات وسبب الإرجاع.")
        tid=user["tenant_id"]
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            sale=c.execute("SELECT * FROM sales WHERE id=? AND tenant_id=? AND status='completed'",(sale_id,tid)).fetchone()
            if not sale:raise BusinessError("الفاتورة غير موجودة.")
            sold_rows=c.execute("SELECT product_id,quantity,unit_price,unit_cost,line_total FROM sale_items WHERE sale_id=?",(sale_id,)).fetchall()
            if sale["subtotal"]:
                shares=[(sale["discount"]*r["line_total"])//sale["subtotal"] for r in sold_rows]
                remainder=sale["discount"]-sum(shares)
                order=sorted(range(len(sold_rows)),key=lambda i:(sale["discount"]*sold_rows[i]["line_total"])%sale["subtotal"],reverse=True)
                for i in order[:remainder]:shares[i]+=1
            else:shares=[0 for _ in sold_rows]
            sold={r["product_id"]:{"quantity":r["quantity"],"unit_price":r["unit_price"],"unit_cost":r["unit_cost"],"net_total":r["line_total"]-shares[i]} for i,r in enumerate(sold_rows)}
            normalized=[];pending={};total=0;returned_cost=0
            for it in items:
                pid=int(it["product_id"]);qty=int(it["quantity"])
                row=sold.get(pid)
                if not row or qty<=0:raise BusinessError("المنتج غير موجود في الفاتورة أو الكمية غير صالحة.")
                returned=c.execute("SELECT COALESCE(SUM(ri.quantity),0) q FROM stock_return_items ri JOIN stock_returns r ON r.id=ri.return_id WHERE r.sale_id=? AND ri.product_id=?",(sale_id,pid)).fetchone()["q"]
                already=returned+pending.get(pid,0)
                if qty>row["quantity"]-already:raise BusinessError("كمية الإرجاع تتجاوز الكمية المباعة.")
                refund=((already+qty)*row["net_total"])//row["quantity"]-(already*row["net_total"])//row["quantity"]
                line_cost=qty*row["unit_cost"]
                total+=refund;returned_cost+=line_cost;pending[pid]=pending.get(pid,0)+qty
                normalized.append((pid,qty,row["unit_price"],row["unit_cost"]))
            cur=c.execute("INSERT INTO stock_returns(tenant_id,sale_id,user_id,reason,total) VALUES(?,?,?,?,?)",(tid,sale_id,user["id"],reason.strip(),total));rid=cur.lastrowid
            for pid,qty,price,cost in normalized:
                c.execute("INSERT INTO stock_return_items(return_id,product_id,quantity,unit_price,unit_cost) VALUES(?,?,?,?,?)",(rid,pid,qty,price,cost))
                c.execute("UPDATE products SET quantity=quantity+? WHERE id=? AND tenant_id=?",(qty,pid,tid))
                c.execute("INSERT INTO stock_movements(tenant_id,product_id,user_id,movement_type,quantity_delta,reason,reference) VALUES(?,?,?,?,?,?,?)",(tid,pid,user["id"],"إرجاع بيع",qty,reason.strip(),str(sale_id)))
            refund=total
            if sale["customer_id"]:
                due=c.execute("SELECT COALESCE(SUM(CASE WHEN direction='debit' THEN amount ELSE -amount END),0) balance FROM customer_ledger WHERE tenant_id=? AND customer_id=? AND reference=?",(tid,sale["customer_id"],sale["invoice_no"])).fetchone()["balance"]
                debt_reduction=min(total,max(0,due))
                if debt_reduction:
                    c.execute("INSERT INTO customer_ledger(tenant_id,customer_id,user_id,direction,amount,description,reference) VALUES(?,?,?,?,?,?,?)",(tid,sale["customer_id"],user["id"],"credit",debt_reduction,"تخفيض دين بسبب إرجاع",sale["invoice_no"]))
                refund=total-debt_reduction
            if refund and sale["payment_method"]=="نقدي":self._cash_tx(c,user,"out","استرجاع مبيعات",refund,str(sale_id))
            self.audit(tid,user["id"],"إرجاع بيع","sale_return",rid,reason,c)
            return {"id":rid,"total":total,"debt_reduction":total-refund,"refund":refund,"returned_cost":returned_cost}


    def dashboard(self,user):
        tid=user["tenant_id"]
        with self.db.connect() as c:
            p=c.execute("SELECT COUNT(*) n,COALESCE(SUM(quantity*purchase_price),0) v FROM products WHERE tenant_id=? AND active=1",(tid,)).fetchone()
            low=c.execute("SELECT COUNT(*) n FROM products WHERE tenant_id=? AND active=1 AND quantity<=min_quantity",(tid,)).fetchone()["n"]
            s=c.execute("SELECT COUNT(*) n,COALESCE(SUM(total),0) v,COALESCE(SUM(total-paid),0) due FROM sales WHERE tenant_id=? AND date(created_at)=date('now','localtime') AND status='completed'",(tid,)).fetchone()
            ex=c.execute("SELECT COALESCE(SUM(amount),0) v FROM expenses WHERE tenant_id=? AND date(expense_date)=date('now','localtime')",(tid,)).fetchone()
        return {"products":p["n"],"stock_value":p["v"],"low_stock":low,"invoices":s["n"],"sales":s["v"],"receivables":s["due"],"expenses":ex["v"]}

    def report_summary(self,user,start_date,end_date):
        self.require(user,"manager","accountant")
        tid=user["tenant_id"]
        with self.db.connect() as c:
            sales=c.execute("SELECT COUNT(*) invoices,COALESCE(SUM(total),0) revenue,COALESCE(SUM(paid),0) collected FROM sales WHERE tenant_id=? AND status='completed' AND date(created_at) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
            costs=c.execute("SELECT COALESCE(SUM(si.quantity*si.unit_cost),0) cost FROM sale_items si JOIN sales s ON s.id=si.sale_id WHERE s.tenant_id=? AND s.status='completed' AND date(s.created_at) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
            returns=c.execute("SELECT COALESCE(SUM(total),0) revenue FROM stock_returns WHERE tenant_id=? AND date(created_at) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
            returned_cost=c.execute("SELECT COALESCE(SUM(ri.quantity*ri.unit_cost),0) cost FROM stock_return_items ri JOIN stock_returns r ON r.id=ri.return_id WHERE r.tenant_id=? AND date(r.created_at) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
            expenses=c.execute("SELECT COALESCE(SUM(amount),0) amount FROM expenses WHERE tenant_id=? AND date(expense_date) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
            purchases=c.execute("SELECT COALESCE(SUM(total),0) amount FROM purchases WHERE tenant_id=? AND date(created_at) BETWEEN ? AND ?",(tid,start_date,end_date)).fetchone()
        revenue=sales["revenue"]-returns["revenue"]
        cost=costs["cost"]-returned_cost["cost"]
        gross=revenue-cost
        return {"invoices":sales["invoices"],"revenue":revenue,"gross_sales":sales["revenue"],"returns":returns["revenue"],"collected":sales["collected"],"cost_of_goods":cost,"gross_profit":gross,"expenses":expenses["amount"],"estimated_net_profit":gross-expenses["amount"],"purchases":purchases["amount"]}


    def list_sales(self,user,search=""):
        self.require(user,"manager","seller","accountant")
        term="%"+search.strip()+"%"
        with self.db.connect() as c:
            rows=c.execute("SELECT s.id,s.invoice_no,s.created_at,s.total,s.paid,s.total-s.paid due,s.payment_method,s.status,COALESCE(cu.name,'زبون نقدي') customer FROM sales s LEFT JOIN customers cu ON cu.id=s.customer_id WHERE s.tenant_id=? AND (s.invoice_no LIKE ? OR cu.name LIKE ?) ORDER BY s.id DESC LIMIT 500",(user["tenant_id"],term,term)).fetchall()
        return [dict(r) for r in rows]

    def sale_items(self,user,sale_id):
        with self.db.connect() as c:
            sale=c.execute("SELECT id FROM sales WHERE id=? AND tenant_id=?",(sale_id,user["tenant_id"])).fetchone()
            if not sale:raise BusinessError("الفاتورة غير موجودة.")
            return [dict(r) for r in c.execute("SELECT product_id,product_name,quantity,unit_price,unit_cost,line_total FROM sale_items WHERE sale_id=?",(sale_id,))]

    def list_purchases(self,user):
        self.require(user,"manager","stock","accountant")
        with self.db.connect() as c:
            return [dict(r) for r in c.execute("SELECT p.id,p.purchase_no,p.created_at,p.total,p.paid,p.total-p.paid due,COALESCE(s.name,'') supplier FROM purchases p LEFT JOIN suppliers s ON s.id=p.supplier_id WHERE p.tenant_id=? ORDER BY p.id DESC LIMIT 500",(user["tenant_id"],))]

    def list_expenses(self,user):
        self.require(user,"manager","accountant")
        with self.db.connect() as c:
            return [dict(r) for r in c.execute("SELECT id,category,description,amount,payment_method,expense_date FROM expenses WHERE tenant_id=? ORDER BY id DESC LIMIT 500",(user["tenant_id"],))]

    def list_stock_movements(self,user,product_id=None):
        self.require(user,"manager","stock","accountant")
        with self.db.connect() as c:
            if product_id:
                rows=c.execute("SELECT m.id,p.name,m.movement_type,m.quantity_delta,m.reason,m.reference,m.created_at FROM stock_movements m JOIN products p ON p.id=m.product_id WHERE m.tenant_id=? AND m.product_id=? ORDER BY m.id DESC LIMIT 500",(user["tenant_id"],product_id)).fetchall()
            else:
                rows=c.execute("SELECT m.id,p.name,m.movement_type,m.quantity_delta,m.reason,m.reference,m.created_at FROM stock_movements m JOIN products p ON p.id=m.product_id WHERE m.tenant_id=? ORDER BY m.id DESC LIMIT 500",(user["tenant_id"],)).fetchall()
        return [dict(r) for r in rows]


    def change_password(self,user,current_password,new_password):
        with self.db.connect() as c:
            row=c.execute("SELECT password_hash FROM users WHERE id=? AND tenant_id=? AND active=1",(user["id"],user["tenant_id"])).fetchone()
            if not row or not verify_password(current_password,row["password_hash"]):raise BusinessError("كلمة المرور الحالية غير صحيحة.")
            new_hash=hash_password(new_password)
            c.execute("UPDATE users SET password_hash=?,failed_attempts=0,locked_until=NULL WHERE id=? AND tenant_id=?",(new_hash,user["id"],user["tenant_id"]))
            self.audit(user["tenant_id"],user["id"],"تغيير كلمة المرور","user",user["id"],None,c)

    def audit_history(self,user,limit=300):
        self.require(user,"manager","accountant")
        with self.db.connect() as c:
            rows=c.execute("SELECT a.id,a.created_at,u.username,a.action,a.entity,a.entity_id,a.details FROM audit_logs a LEFT JOIN users u ON u.id=a.user_id WHERE a.tenant_id=? ORDER BY a.id DESC LIMIT ?",(user["tenant_id"],min(int(limit),1000))).fetchall()
        return [dict(r) for r in rows]
