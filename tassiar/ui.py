import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from .database import Database
from .services import Services,BusinessError
BG="#0b1220"; PANEL="#111c2e"; PANEL2="#17243a"; ACCENT="#19a7a1"; TEXT="#edf3fa"; MUTED="#9aabc0"
class TASSIARApp(tk.Tk):
 def __init__(self):
  super().__init__(); self.title("TASSIAR | نظام إدارة المحلات"); self.geometry("1250x780"); self.minsize(1000,650)
  self.configure(bg=BG); self.db=Database(); self.s=Services(self.db); self.user=None; self.cart=[]
  st=ttk.Style(self); st.theme_use("clam"); st.configure("Treeview",background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=31,font=("Segoe UI",10)); st.configure("Treeview.Heading",background=PANEL2,foreground=TEXT,font=("Segoe UI",10,"bold"))
  self.show_setup() if not self.db.is_configured() else self.show_login()
 def clear(self):
  for w in self.winfo_children():w.destroy()
 def entry(self,p,show=None):
  return tk.Entry(p,justify="right",font=("Segoe UI",11),bg="#0c1728",fg=TEXT,insertbackground=TEXT,relief="flat",show=show,highlightthickness=1,highlightbackground="#293b54",highlightcolor=ACCENT)
 def btn(self,p,t,fn,primary=False):
  return tk.Button(p,text=t,command=fn,bg=ACCENT if primary else PANEL2,fg="white",activebackground="#138984",relief="flat",bd=0,cursor="hand2",font=("Segoe UI",10,"bold"),padx=17,pady=10)
 def field(self,p,title,show=None):
  tk.Label(p,text=title,bg=p.cget("bg"),fg=MUTED,font=("Segoe UI",10,"bold"),anchor="e").pack(anchor="e",pady=(9,3))
  e=self.entry(p,show);e.pack(fill="x",ipady=8);return e
 def auth(self,title,sub):
  self.clear();base=tk.Frame(self,bg=BG);base.pack(fill="both",expand=True)
  c=tk.Frame(base,bg=PANEL,padx=36,pady=30,highlightthickness=1,highlightbackground="#293b54");c.place(relx=.5,rely=.5,anchor="center",width=430)
  tk.Label(c,text="TASSIAR",bg=PANEL,fg=ACCENT,font=("Segoe UI",26,"bold")).pack(anchor="e")
  tk.Label(c,text=title,bg=PANEL,fg=TEXT,font=("Segoe UI",17,"bold")).pack(anchor="e",pady=(12,3))
  tk.Label(c,text=sub,bg=PANEL,fg=MUTED,font=("Segoe UI",10)).pack(anchor="e")
  return c
 def show_setup(self):
  c=self.auth("إعداد المؤسسة لأول مرة","أنشئ المؤسسة وحساب المدير")
  n=self.field(c,"اسم المؤسسة");code=self.field(c,"رمز المؤسسة");full=self.field(c,"اسم المدير");u=self.field(c,"اسم المستخدم");p=self.field(c,"كلمة المرور — 10 أحرف على الأقل","•");p2=self.field(c,"تأكيد كلمة المرور","•")
  def save():
   if p.get()!=p2.get():messagebox.showerror("خطأ","كلمتا المرور غير متطابقتين.");return
   try:self.s.setup_tenant(n.get(),code.get(),u.get(),full.get(),p.get());messagebox.showinfo("تم","تم إنشاء المؤسسة. سجّل الدخول.");self.show_login()
   except (BusinessError,ValueError) as e:messagebox.showerror("تعذر الإنشاء",str(e))
  self.btn(c,"إنشاء المؤسسة",save,True).pack(fill="x",pady=(20,0))
 def show_login(self):
  c=self.auth("تسجيل الدخول","أدخل رمز المؤسسة وبيانات حسابك")
  code=self.field(c,"رمز المؤسسة");u=self.field(c,"اسم المستخدم");p=self.field(c,"كلمة المرور","•")
  def go():
   try:self.user=self.s.login(code.get(),u.get(),p.get());self.show_main()
   except BusinessError as e:messagebox.showerror("تعذر الدخول",str(e))
  self.btn(c,"دخول",go,True).pack(fill="x",pady=(20,0));p.bind("<Return>",lambda _:go())
 def show_main(self):
  self.clear();top=tk.Frame(self,bg=PANEL);top.pack(fill="x")
  tk.Label(top,text=f"TASSIAR  |  {self.user['tenant_name']}",bg=PANEL,fg=TEXT,font=("Segoe UI",15,"bold")).pack(side="right",padx=22,pady=16)
  tk.Label(top,text=self.user["full_name"],bg=PANEL,fg=MUTED).pack(side="right",padx=12);self.btn(top,"تسجيل الخروج",self.show_login).pack(side="left",padx=16,pady=9)
  body=tk.Frame(self,bg=BG);body.pack(fill="both",expand=True);nav=tk.Frame(body,bg=PANEL,width=200);nav.pack(side="right",fill="y")
  self.area=tk.Frame(body,bg=BG,padx=24,pady=22);self.area.pack(side="left",fill="both",expand=True)
  for t,f in [("لوحة التحكم",self.dashboard),("المنتجات والمخزون",self.products),("نقطة البيع",self.pos)]:
   tk.Button(nav,text=t,command=f,bg=PANEL,fg=TEXT,activebackground=PANEL2,relief="flat",anchor="e",font=("Segoe UI",11,"bold"),padx=20,pady=18).pack(fill="x")
  self.dashboard()
 def clear_area(self):
  for w in self.area.winfo_children():w.destroy()
 def heading(self,t,sub):
  tk.Label(self.area,text=t,bg=BG,fg=TEXT,font=("Segoe UI",21,"bold"),anchor="e").pack(fill="x")
  tk.Label(self.area,text=sub,bg=BG,fg=MUTED,font=("Segoe UI",10),anchor="e").pack(fill="x",pady=(4,18))
 def dashboard(self):
  self.clear_area();self.heading("لوحة التحكم","ملخص المبيعات والمخزون المسجلين");d=self.s.dashboard(self.user["tenant_id"])
  cards=[("مبيعات اليوم",f'{d["sales"]:,} دج'),("فواتير اليوم",d["invoices"]),("عدد المنتجات",d["products"]),("قيمة المخزون",f'{d["stock_value"]:,} دج'),("مخزون منخفض",d["low_stock"])]
  g=tk.Frame(self.area,bg=BG);g.pack(fill="x")
  for i,(a,b) in enumerate(cards):
   x=tk.Frame(g,bg=PANEL,padx=18,pady=22);x.grid(row=i//3,column=2-i%3,sticky="nsew",padx=6,pady=6)
   tk.Label(x,text=a,bg=PANEL,fg=MUTED).pack(anchor="e");tk.Label(x,text=str(b),bg=PANEL,fg=ACCENT,font=("Segoe UI",18,"bold")).pack(anchor="e",pady=8)
  for i in range(3):g.columnconfigure(i,weight=1)
  tk.Label(self.area,text="الأرباح الصافية والتقارير المالية المتقدمة لم تُفعّل بعد.",bg=BG,fg=MUTED).pack(anchor="e",pady=22)
 def products(self):
  self.clear_area();self.heading("المنتجات والمخزون","ابحث بالاسم أو الكود أو الباركود — انقر مرتين للتعديل")
  bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x",pady=(0,10));q=self.entry(bar);q.pack(side="right",fill="x",expand=True,ipady=8,padx=8)
  tree=ttk.Treeview(self.area,columns=("sku","barcode","name","buy","sell","qty","min"),show="headings")
  heads={"sku":"الكود","barcode":"الباركود","name":"اسم المنتج","buy":"شراء","sell":"بيع","qty":"الكمية","min":"حد التنبيه"}
  for k,v in heads.items():tree.heading(k,text=v);tree.column(k,anchor="e",width=115 if k!="name" else 280)
  tree.pack(fill="both",expand=True)
  def load():
   tree.delete(*tree.get_children())
   for p in self.s.list_products(self.user["tenant_id"],q.get()):tree.insert("","end",iid=str(p["id"]),values=(p["sku"],p["barcode"] or "",p["name"],p["purchase_price"],p["sale_price"],p["quantity"],p["min_quantity"]))
  self.btn(bar,"بحث",load).pack(side="right");self.btn(bar,"إضافة منتج",lambda:self.product_dialog(refresh=load),True).pack(side="left")
  def edit(_):
   sel=tree.selection()
   if sel:
    p=next((x for x in self.s.list_products(self.user["tenant_id"]) if str(x["id"])==sel[0]),None)
    if p:self.product_dialog(p,load)
  tree.bind("<Double-1>",edit);q.bind("<Return>",lambda _:load());load()
 def product_dialog(self,p=None,refresh=None):
  w=tk.Toplevel(self);w.title("بيانات المنتج");w.geometry("430x590");w.configure(bg=PANEL);w.transient(self);w.grab_set()
  tk.Label(w,text="بيانات المنتج",bg=PANEL,fg=TEXT,font=("Segoe UI",16,"bold")).pack(anchor="e",padx=20,pady=12);fields={}
  for k,t in [("name","اسم المنتج"),("sku","الكود الداخلي"),("barcode","الباركود"),("purchase_price","سعر الشراء"),("sale_price","سعر البيع"),("wholesale_price","سعر الجملة"),("quantity","الكمية"),("min_quantity","الحد الأدنى")]:
   e=self.field(w,t)
   if p:e.insert(0,str(p.get(k) or ""))
   elif k not in ("name","sku","barcode"):e.insert(0,"0")
   e.pack_configure(padx=20);fields[k]=e
  def save():
   d={k:e.get().strip() for k,e in fields.items()}
   try:
    if p:self.s.update_product(self.user,p["id"],d)
    else:self.s.add_product(self.user,d)
    if refresh:refresh()
    w.destroy()
   except (BusinessError,ValueError) as e:messagebox.showerror("خطأ",str(e),parent=w)
  self.btn(w,"حفظ",save,True).pack(fill="x",padx=20,pady=16)
 def pos(self):
  self.clear_area();self.heading("نقطة البيع","امسح الباركود بقارئ يعمل كلوحة مفاتيح ثم اضغط Enter")
  bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x");scan=self.entry(bar);scan.pack(side="right",fill="x",expand=True,ipady=9,padx=8)
  tree=ttk.Treeview(self.area,columns=("name","qty","price","total"),show="headings",height=13)
  for k,t in [("name","المنتج"),("qty","الكمية"),("price","السعر"),("total","الإجمالي")]:tree.heading(k,text=t);tree.column(k,anchor="e",width=150)
  tree.pack(fill="both",expand=True,pady=12);total=tk.Label(self.area,text="الإجمالي: 0 دج",bg=BG,fg=ACCENT,font=("Segoe UI",18,"bold"));total.pack(anchor="e",pady=8)
  def draw():
   tree.delete(*tree.get_children())
   for i,x in enumerate(self.cart):tree.insert("","end",iid=str(i),values=(x["name"],x["quantity"],x["unit_price"],x["unit_price"]*x["quantity"]))
   total.config(text=f'الإجمالي: {sum(x["unit_price"]*x["quantity"] for x in self.cart):,} دج')
  def add():
   code=scan.get().strip()
   if code:
    p=self.s.get_product_by_barcode(self.user["tenant_id"],code)
    if not p:messagebox.showwarning("غير موجود","الباركود غير مسجل. أضف المنتج أولاً.")
    else:
     old=next((x for x in self.cart if x["product_id"]==p["id"]),None)
     if old:old["quantity"]+=1
     else:self.cart.append({"product_id":p["id"],"name":p["name"],"quantity":1,"unit_price":p["sale_price"]})
     draw()
   scan.delete(0,"end");scan.focus_set()
  scan.bind("<Return>",lambda _:add());self.btn(bar,"إضافة",add).pack(side="right")
  actions=tk.Frame(self.area,bg=BG);actions.pack(fill="x")
  def remove():
   if tree.selection():self.cart.pop(int(tree.selection()[0]));draw()
  def checkout():
   if not self.cart:messagebox.showwarning("تنبيه","الفاتورة فارغة.");return
   due=sum(x["unit_price"]*x["quantity"] for x in self.cart);paid=simpledialog.askinteger("الدفع","المبلغ المستلم بالدينار:",initialvalue=due,minvalue=0,parent=self)
   if paid is None:return
   try:
    r=self.s.complete_sale(self.user,self.cart,paid);self.cart=[];draw()
    messagebox.showinfo("تم حفظ البيع",f'رقم الفاتورة: {r["invoice_no"]}\nالإجمالي: {r["total"]:,} دج\nالباقي: {r["change"]:,} دج')
   except BusinessError as e:messagebox.showerror("تعذر البيع",str(e))
  self.btn(actions,"حذف السطر المحدد",remove).pack(side="right");self.btn(actions,"إتمام البيع",checkout,True).pack(side="left");scan.focus_set()
