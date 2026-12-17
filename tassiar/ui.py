import csv
import html
import tempfile
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from .database import Database
from .services import Services, BusinessError
from .backup import create_encrypted_backup, restore_encrypted_backup

BG="#0b1220"; PANEL="#111b2d"; PANEL2="#18263b"; ACCENT="#24b8a9"
TEXT="#f3f6fb"; MUTED="#91a2b8"; RED="#e06b75"
BORDER="#26364d"; SURFACE="#0e1727"; GOLD="#e6b566"

class TASSIARApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TASSIAR | نظام إدارة المحلات")
        self.geometry("1380x850");self.minsize(1080,700);self.configure(bg=BG)
        self.db=Database();self.s=Services(self.db);self.user=None;self.cart=[]
        self.option_add("*Font", ("Segoe UI", 10))
        style=ttk.Style(self);style.theme_use("clam")
        style.configure("Treeview",background=SURFACE,foreground=TEXT,fieldbackground=SURFACE,rowheight=38,font=("Segoe UI",10),borderwidth=0)
        style.configure("Treeview.Heading",background=PANEL2,foreground="#c8d5e5",font=("Segoe UI",9,"bold"),relief="flat",padding=(12,12))
        style.map("Treeview",background=[("selected","#174b50")],foreground=[("selected","white")])
        style.configure("TCombobox",fieldbackground=SURFACE,background=PANEL2,foreground=TEXT,arrowcolor=TEXT,padding=8)
        style.configure("Vertical.TScrollbar",background=PANEL2,troughcolor=BG,arrowcolor=MUTED,bordercolor=BG)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW",self.destroy)
        self.session_timer=None
        self.bind_all("<Any-KeyPress>",self._touch_session)
        self.bind_all("<Button>",self._touch_session)
        self.show_setup() if not self.db.is_configured() else self.show_login()

    def clear(self):
        for w in self.winfo_children():w.destroy()

    def entry(self,parent,show=None):
        return tk.Entry(parent,justify="right",font=("Segoe UI",11),bg=SURFACE,fg=TEXT,insertbackground=TEXT,relief="flat",show=show,highlightthickness=1,highlightbackground=BORDER,highlightcolor=ACCENT)

    def button(self,parent,label,command,primary=False):
        return tk.Button(parent,text=label,command=command,bg=ACCENT if primary else PANEL2,fg="#071820" if primary else TEXT,activebackground="#1b9c91",activeforeground="white",relief="flat",bd=0,cursor="hand2",font=("Segoe UI",9,"bold"),padx=17,pady=10)

    def field(self,parent,label,default="",show=None):
        tk.Label(parent,text=label,bg=parent.cget("bg"),fg=MUTED,font=("Segoe UI",10,"bold"),anchor="e").pack(fill="x",pady=(8,3))
        e=self.entry(parent,show);e.pack(fill="x",ipady=7);e.insert(0,str(default));return e

    def auth_card(self,title,subtitle):
        self.clear()
        base=tk.Frame(self,bg=BG);base.pack(fill="both",expand=True)
        # لوحة جانبية تعريفية تمنح شاشة الدخول هوية منتج متكاملة
        left=tk.Frame(base,bg="#101f33",width=440);left.pack(side="left",fill="y");left.pack_propagate(False)
        tk.Label(left,text="T",bg="#101f33",fg=ACCENT,font=("Segoe UI",58,"bold")).pack(anchor="w",padx=48,pady=(120,0))
        tk.Label(left,text="TASSIAR",bg="#101f33",fg=TEXT,font=("Segoe UI",25,"bold")).pack(anchor="w",padx=52,pady=(2,8))
        tk.Label(left,text="SMART BUSINESS MANAGEMENT",bg="#101f33",fg=MUTED,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=54)
        tk.Frame(left,bg=ACCENT,height=3,width=64).pack(anchor="w",padx=54,pady=28)
        tk.Label(left,text="إدارة أكثر وضوحاً.\nقرارات أفضل كل يوم.",bg="#101f33",fg=TEXT,font=("Segoe UI",20,"bold"),justify="left").pack(anchor="w",padx=52)
        tk.Label(left,text="نظام محلي لإدارة المبيعات والمخزون\nوالعمليات المالية للمؤسسات الصغيرة.",bg="#101f33",fg=MUTED,font=("Segoe UI",11),justify="left").pack(anchor="w",padx=52,pady=16)
        right=tk.Frame(base,bg=BG);right.pack(side="left",fill="both",expand=True)
        c=tk.Frame(right,bg=PANEL,padx=38,pady=34,highlightthickness=1,highlightbackground=BORDER)
        c.place(relx=.5,rely=.5,anchor="center",width=470)
        tk.Label(c,text=title,bg=PANEL,fg=TEXT,font=("Segoe UI",20,"bold")).pack(anchor="e",pady=(4,7))
        tk.Label(c,text=subtitle,bg=PANEL,fg=MUTED,font=("Segoe UI",10)).pack(anchor="e",pady=(0,18))
        return c

    def show_setup(self):
        c=self.auth_card("إعداد المؤسسة لأول مرة","إنشاء قاعدة بيانات محلية وحساب المدير")
        name=self.field(c,"اسم المؤسسة");code=self.field(c,"رمز المؤسسة — أحرف إنجليزية وأرقام")
        full=self.field(c,"اسم المدير");username=self.field(c,"اسم المستخدم")
        password=self.field(c,"كلمة المرور — 12 حرفاً على الأقل",show="•")
        confirm=self.field(c,"تأكيد كلمة المرور",show="•")
        def save():
            if password.get()!=confirm.get():messagebox.showerror("خطأ","كلمتا المرور غير متطابقتين.");return
            try:
                self.s.setup_tenant(name.get(),code.get(),username.get(),full.get(),password.get())
                messagebox.showinfo("تم","تم إنشاء المؤسسة. سجل الدخول الآن.");self.show_login()
            except (BusinessError,ValueError) as e:messagebox.showerror("تعذر الإنشاء",str(e))
        self.button(c,"إنشاء المؤسسة",save,True).pack(fill="x",pady=(20,0))

    def show_login(self):
        c=self.auth_card("تسجيل الدخول","أدخل رمز المؤسسة وبيانات المستخدم")
        code=self.field(c,"رمز المؤسسة");username=self.field(c,"اسم المستخدم");password=self.field(c,"كلمة المرور",show="•")
        def go():
            try:self.user=self.s.login(code.get(),username.get(),password.get());self.show_main()
            except BusinessError as e:messagebox.showerror("تعذر الدخول",str(e))
        self.button(c,"دخول",go,True).pack(fill="x",pady=(20,0));password.bind("<Return>",lambda _ :go())

    def show_main(self):
        self.clear();self.cart=[];self._nav_items={}
        shell=tk.Frame(self,bg=BG);shell.pack(fill="both",expand=True)
        # شريط علوي ثابت
        top=tk.Frame(shell,bg=PANEL,height=72,highlightthickness=1,highlightbackground=BORDER)
        top.pack(side="top",fill="x");top.pack_propagate(False)
        brand=tk.Frame(top,bg=PANEL);brand.pack(side="right",padx=24)
        tk.Label(brand,text="T",bg=PANEL,fg=ACCENT,font=("Segoe UI",24,"bold")).pack(side="right",padx=(0,9))
        tk.Label(brand,text="TASSIAR",bg=PANEL,fg=TEXT,font=("Segoe UI",15,"bold")).pack(side="right")
        tk.Frame(top,bg=BORDER,width=1,height=34).pack(side="right",padx=20,pady=18)
        tk.Label(top,text=self.user["tenant_name"],bg=PANEL,fg=TEXT,font=("Segoe UI",11,"bold")).pack(side="right")
        userbox=tk.Frame(top,bg=PANEL);userbox.pack(side="left",padx=22)
        tk.Label(userbox,text=self.user["full_name"],bg=PANEL,fg=TEXT,font=("Segoe UI",10,"bold")).pack(side="right",padx=8)
        tk.Label(userbox,text=self.user["role"],bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(side="right")
        self.button(top,"تسجيل الخروج",self.logout).pack(side="left",padx=18,pady=14)
        content=tk.Frame(shell,bg=BG);content.pack(fill="both",expand=True)
        nav=tk.Frame(content,bg=PANEL,width=238,highlightthickness=1,highlightbackground=BORDER)
        nav.pack(side="right",fill="y");nav.pack_propagate(False)
        tk.Label(nav,text="مساحة العمل",bg=PANEL,fg=MUTED,font=("Segoe UI",9,"bold"),anchor="e").pack(fill="x",padx=20,pady=(24,10))
        # مساحة عمل قابلة للتمرير مع بقاء الشريط العلوي والقائمة الجانبية ثابتين
        workspace=tk.Frame(content,bg=BG)
        workspace.pack(side="left",fill="both",expand=True)
        self.workspace_canvas=tk.Canvas(workspace,bg=BG,highlightthickness=0,borderwidth=0)
        workspace_scroll=ttk.Scrollbar(workspace,orient="vertical",command=self.workspace_canvas.yview,style="Vertical.TScrollbar")
        self.workspace_canvas.configure(yscrollcommand=workspace_scroll.set)
        workspace_scroll.pack(side="right",fill="y")
        self.workspace_canvas.pack(side="left",fill="both",expand=True)
        self.area=tk.Frame(self.workspace_canvas,bg=BG,padx=30,pady=26)
        self._workspace_window=self.workspace_canvas.create_window((0,0),window=self.area,anchor="nw")
        self.area.bind("<Configure>",lambda _ :self.workspace_canvas.configure(scrollregion=self.workspace_canvas.bbox("all")))
        self.workspace_canvas.bind("<Configure>",lambda e:self.workspace_canvas.itemconfigure(self._workspace_window,width=e.width))
        self.workspace_canvas.bind("<Enter>",self._enable_workspace_wheel)
        self.workspace_canvas.bind("<Leave>",self._disable_workspace_wheel)
        items=[("لوحة التحكم","⌂",self.dashboard,("manager","seller","stock","accountant")),
               ("نقطة البيع","＋",self.pos,("manager","seller")),
               ("الفواتير والمبيعات","▤",self.sales,("manager","seller","accountant")),
               ("المنتجات والمخزون","▦",self.products,("manager","stock")),
               ("المشتريات","⇩",self.purchases,("manager","stock","accountant")),
               ("الزبائن","♙",lambda:self.parties("customer"),("manager","seller","accountant")),
               ("الموردون","♧",lambda:self.parties("supplier"),("manager","stock","accountant")),
               ("المصاريف","−",self.expenses,("manager","accountant")),
               ("الصندوق","▣",self.cash,("manager","seller")),
               ("التقارير والأرباح","▥",self.reports,("manager","accountant")),
               ("المستخدمون","♧",self.users,("manager",)),
               ("سجل التدقيق","◷",self.audit_view,("manager","accountant")),
               ("تغيير كلمة المرور","⚿",self.password_change,("manager","seller","stock","accountant")),
               ("النسخ الاحتياطي","↥",self.backups,("manager",))]
        for label,ico,fn,roles in items:
            if self.user["role"] in roles:
                b=tk.Button(nav,text=f"{ico}    {label}",command=lambda f=fn,l=label:self.navigate(f,l),
                    bg=PANEL,fg=MUTED,activebackground=PANEL2,activeforeground=TEXT,
                    relief="flat",bd=0,anchor="e",font=("Segoe UI",10,"bold"),
                    padx=20,pady=12,cursor="hand2")
                b.pack(fill="x",padx=10,pady=2);self._nav_items[label]=b
        tk.Frame(nav,bg=BORDER,height=1).pack(fill="x",padx=18,pady=18)
        tk.Label(nav,text="TASSIAR BUSINESS SUITE",bg=PANEL,fg="#60738d",font=("Segoe UI",8,"bold")).pack(side="bottom",pady=18)
        self.navigate(self.dashboard,"لوحة التحكم")
        self._touch_session()

    def _enable_workspace_wheel(self,event=None):
        # تفعيل عجلة الفأرة أثناء وجود المؤشر داخل مساحة العمل فقط
        self.bind_all("<MouseWheel>",self._workspace_mousewheel)
        self.bind_all("<Button-4>",self._workspace_mousewheel_linux)
        self.bind_all("<Button-5>",self._workspace_mousewheel_linux)

    def _disable_workspace_wheel(self,event=None):
        self.unbind_all("<MouseWheel>")
        self.unbind_all("<Button-4>")
        self.unbind_all("<Button-5>")

    def _workspace_mousewheel(self,event):
        # اترك تمرير الجداول الداخلية لسلوك Treeview الطبيعي
        widget=event.widget
        while widget is not None:
            if isinstance(widget,ttk.Treeview):
                return
            widget=getattr(widget,"master",None)
        if getattr(event,"delta",0):
            self.workspace_canvas.yview_scroll(int(-event.delta/120),"units")

    def _workspace_mousewheel_linux(self,event):
        widget=event.widget
        while widget is not None:
            if isinstance(widget,ttk.Treeview):
                return
            widget=getattr(widget,"master",None)
        self.workspace_canvas.yview_scroll(-1 if event.num==4 else 1,"units")

    def navigate(self,fn,label):
        for name,button in self._nav_items.items():
            active=name==label
            button.configure(bg="#173b43" if active else PANEL,fg=ACCENT if active else MUTED,
                             activebackground="#173b43" if active else PANEL2)
        fn()

    def _touch_session(self,event=None):
        if self.user:
            if self.session_timer:
                try:self.after_cancel(self.session_timer)
                except tk.TclError:pass
            self.session_timer=self.after(15*60*1000,self._expire_session)

    def _expire_session(self):
        self.session_timer=None;self.user=None;self.show_login()
        messagebox.showwarning("انتهاء الجلسة","تم قفل الجلسة بعد 15 دقيقة من عدم النشاط.")

    def logout(self):
        if self.session_timer:
            try:self.after_cancel(self.session_timer)
            except tk.TclError:pass
        self.session_timer=None;self.user=None;self.cart=[];self.show_login()

    def clear_area(self):
        for w in self.area.winfo_children():w.destroy()

    def heading(self,title,subtitle=""):
        head=tk.Frame(self.area,bg=BG);head.pack(fill="x",pady=(0,20))
        tk.Label(head,text="TASSIAR  /  WORKSPACE",bg=BG,fg=ACCENT,font=("Segoe UI",8,"bold"),anchor="e").pack(fill="x")
        tk.Label(head,text=title,bg=BG,fg=TEXT,font=("Segoe UI",24,"bold"),anchor="e").pack(fill="x",pady=(5,2))
        if subtitle:tk.Label(head,text=subtitle,bg=BG,fg=MUTED,font=("Segoe UI",10),anchor="e").pack(fill="x",pady=(2,0))

    def dialog(self,title,fields,on_save,width=470):
        w=tk.Toplevel(self);w.title(title);w.geometry(f"{width}x{min(780,180+len(fields)*76)}")
        w.configure(bg=PANEL);w.transient(self);w.grab_set()
        tk.Label(w,text=title,bg=PANEL,fg=TEXT,font=("Segoe UI",16,"bold")).pack(anchor="e",padx=22,pady=14)
        body=tk.Frame(w,bg=PANEL,padx=22);body.pack(fill="both",expand=True)
        controls={}
        for key,label,default,kind in fields:
            if kind=="choice":
                tk.Label(body,text=label,bg=PANEL,fg=MUTED,anchor="e").pack(fill="x",pady=(8,3))
                var=tk.StringVar(value=default);widget=ttk.Combobox(body,textvariable=var,values=kind[1] if isinstance(kind,tuple) else [],state="readonly")
                widget.pack(fill="x",ipady=5);controls[key]=var
            else:
                controls[key]=self.field(body,label,default,show="•" if kind=="password" else None)
        def save():
            data={k:(v.get() if hasattr(v,"get") else str(v)) for k,v in controls.items()}
            try:
                on_save(data);w.destroy()
            except (BusinessError,ValueError,TypeError) as e:messagebox.showerror("تعذر الحفظ",str(e),parent=w)
        self.button(w,"حفظ",save,True).pack(fill="x",padx=22,pady=18)

    def table(self,columns,rows):
        outer=tk.Frame(self.area,bg=PANEL,highlightthickness=1,highlightbackground=BORDER)
        outer.pack(fill="both",expand=True,pady=8)
        tree=ttk.Treeview(outer,columns=[x[0] for x in columns],show="headings")
        for key,label,width in columns:
            tree.heading(key,text=label);tree.column(key,anchor="e",width=width,minwidth=55)
        sy=ttk.Scrollbar(outer,orient="vertical",command=tree.yview,style="Vertical.TScrollbar")
        sx=ttk.Scrollbar(outer,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        tree.grid(row=0,column=0,sticky="nsew",padx=(8,0),pady=8)
        sy.grid(row=0,column=1,sticky="ns",pady=8,padx=(0,8))
        sx.grid(row=1,column=0,sticky="ew",padx=(8,0))
        outer.rowconfigure(0,weight=1);outer.columnconfigure(0,weight=1)
        tree.tag_configure("odd",background="#111d30");tree.tag_configure("even",background="#0d1828")
        for i,row in enumerate(rows):
            tree.insert("","end",iid=str(row.get("id",i)),values=[row.get(x[0],"") for x in columns],tags=("odd" if i%2 else "even",))
        return tree

    def dashboard(self):
        self.clear_area();self.heading("لوحة التحكم","نظرة تشغيلية سريعة على أداء المؤسسة — جميع القيم بالدينار الجزائري")
        d=self.s.dashboard(self.user)
        welcome=tk.Frame(self.area,bg="#14283b",padx=22,pady=18,highlightthickness=1,highlightbackground="#24465a")
        welcome.pack(fill="x",pady=(0,18))
        tk.Label(welcome,text="مرحباً، "+self.user["full_name"],bg="#14283b",fg=TEXT,font=("Segoe UI",15,"bold"),anchor="e").pack(fill="x")
        tk.Label(welcome,text="إليك ملخص النشاط المسجل في النظام.",bg="#14283b",fg=MUTED,font=("Segoe UI",10),anchor="e").pack(fill="x",pady=(5,0))
        cards=[("مبيعات اليوم",f'{d["sales"]:,} دج',"إجمالي قيمة المبيعات"),
               ("الفواتير",str(d["invoices"]),"عدد الفواتير المسجلة"),
               ("المنتجات",str(d["products"]),"أصناف في قاعدة البيانات"),
               ("قيمة المخزون",f'{d["stock_value"]:,} دج',"حسب تكلفة الشراء"),
               ("ديون الزبائن",f'{d["receivables"]:,} دج',"مبالغ مستحقة التحصيل"),
               ("مصاريف اليوم",f'{d["expenses"]:,} دج',"المصاريف المسجلة اليوم"),
               ("تنبيهات المخزون",str(d["low_stock"]),"أصناف عند حد إعادة الطلب")]
        grid=tk.Frame(self.area,bg=BG);grid.pack(fill="x")
        for i,(label,value,note) in enumerate(cards):
            card=tk.Frame(grid,bg=PANEL,padx=18,pady=17,highlightthickness=1,highlightbackground=BORDER)
            card.grid(row=i//4,column=3-i%4,sticky="nsew",padx=6,pady=6)
            tk.Frame(card,bg=ACCENT if i in (0,6) else "#40536b",height=3).pack(fill="x",pady=(0,13))
            tk.Label(card,text=label,bg=PANEL,fg=MUTED,font=("Segoe UI",9,"bold"),anchor="e").pack(fill="x")
            tk.Label(card,text=str(value),bg=PANEL,fg=ACCENT if i in (0,6) else TEXT,font=("Segoe UI",19,"bold"),anchor="e").pack(fill="x",pady=(8,4))
            tk.Label(card,text=note,bg=PANEL,fg="#71839b",font=("Segoe UI",8),anchor="e").pack(fill="x")
        for i in range(4):grid.columnconfigure(i,weight=1)
        lower=tk.Frame(self.area,bg=BG);lower.pack(fill="x",pady=(16,0))
        info=tk.Frame(lower,bg=PANEL,padx=18,pady=16,highlightthickness=1,highlightbackground=BORDER)
        info.pack(fill="x")
        tk.Label(info,text="معلومة تشغيلية",bg=PANEL,fg=TEXT,font=("Segoe UI",11,"bold"),anchor="e").pack(fill="x")
        tk.Label(info,text="حافظ على إغلاق وردية الصندوق يومياً، ونفّذ نسخة احتياطية مشفرة بانتظام.",bg=PANEL,fg=MUTED,font=("Segoe UI",9),anchor="e").pack(fill="x",pady=(7,0))
        tk.Label(self.area,text="تنبيه محاسبي: الربح الظاهر في التقارير تقديري تشغيلي، وليس بديلاً عن المحاسبة القانونية والضرائب.",bg=BG,fg="#71839b",font=("Segoe UI",8),anchor="e").pack(fill="x",pady=14)

    def products(self):
        self.clear_area();self.heading("المنتجات والمخزون","إدارة الأسعار والباركود والكميات وحركات المخزون")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x",pady=(0,8));q=self.entry(bar);q.pack(side="right",fill="x",expand=True,ipady=8,padx=6)
        columns=[("id","ID",45),("sku","الكود",100),("barcode","الباركود",130),("name","المنتج",230),("purchase_price","شراء",85),("sale_price","بيع",85),("quantity","المخزون",75),("min_quantity","حد التنبيه",85)]
        tree=self.table(columns,[])
        def load():
            tree.delete(*tree.get_children())
            for p in self.s.list_products(self.user,q.get()):
                tree.insert("","end",iid=str(p["id"]),values=(p["id"],p["sku"],p["barcode"] or "",p["name"],p["purchase_price"],p["sale_price"],p["quantity"],p["min_quantity"]))
        def add():
            fields=[("name","اسم المنتج","","text"),("sku","الكود الداخلي","","text"),("barcode","الباركود","","text"),("category","الصنف","","text"),("unit","الوحدة","قطعة","text"),("purchase_price","سعر الشراء","0","text"),("sale_price","سعر البيع","0","text"),("wholesale_price","سعر الجملة","0","text"),("quantity","الرصيد الافتتاحي","0","text"),("min_quantity","حد التنبيه","0","text")]
            self.dialog("إضافة منتج",fields,lambda d:(self.s.add_product(self.user,d),load()))
        def edit(_=None):
            if not tree.selection():return
            pid=int(tree.selection()[0]);p=next((x for x in self.s.list_products(self.user) if x["id"]==pid),None)
            if not p:return
            fields=[(k,l,str(p.get(k,"") or ""), "text") for k,l in [("name","اسم المنتج"),("sku","الكود"),("barcode","الباركود"),("category","الصنف"),("unit","الوحدة"),("purchase_price","سعر الشراء"),("sale_price","سعر البيع"),("wholesale_price","سعر الجملة"),("quantity","الكمية الحالية"),("min_quantity","حد التنبيه")]]
            self.dialog("تعديل منتج",fields,lambda d:(self.s.update_product(self.user,pid,d),load()))
        def adjust():
            if not tree.selection():messagebox.showwarning("تنبيه","حدد منتجاً أولاً.");return
            pid=int(tree.selection()[0])
            self.dialog("تسوية المخزون",[("delta","الزيادة أو النقصان (+/-)","0","text"),("reason","سبب التسوية","","text")],lambda d:(self.s.adjust_stock(self.user,pid,int(d["delta"]),d["reason"]),load()))
        def export_csv():
            path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")])
            if not path:return
            records=self.s.list_products(self.user,q.get())
            with open(path,"w",newline="",encoding="utf-8-sig") as f:
                writer=csv.DictWriter(f,fieldnames=["sku","barcode","name","category","unit","purchase_price","sale_price","wholesale_price","quantity","min_quantity"]);writer.writeheader();writer.writerows([{k:r.get(k,"") for k in writer.fieldnames} for r in records])
            messagebox.showinfo("تم","تم تصدير المنتجات إلى CSV.")
        self.button(bar,"بحث",load).pack(side="right");self.button(bar,"تصدير CSV",export_csv).pack(side="left",padx=3);self.button(bar,"إضافة منتج",add,True).pack(side="left",padx=3);self.button(bar,"تعديل",edit).pack(side="left",padx=3);self.button(bar,"تسوية مخزون",adjust).pack(side="left",padx=3)
        q.bind("<Return>",lambda _:load());tree.bind("<Double-1>",edit);load()

    def pos(self):
        self.clear_area();self.heading("نقطة البيع","قارئ الباركود يعمل كلوحة مفاتيح؛ يمكن البحث بالكود الداخلي أيضاً")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x");scan=self.entry(bar);scan.pack(side="right",fill="x",expand=True,ipady=9,padx=6)
        cart_frame=tk.Frame(self.area,bg=BG);cart_frame.pack(fill="both",expand=True,pady=12)
        tree=ttk.Treeview(cart_frame,columns=("name","qty","price","total"),show="headings",height=12)
        for k,t in [("name","المنتج"),("qty","الكمية"),("price","السعر"),("total","الإجمالي")]:tree.heading(k,text=t);tree.column(k,anchor="e",width=170)
        tree.pack(fill="both",expand=True)
        total_label=tk.Label(self.area,text="الإجمالي: 0 دج",bg=BG,fg=ACCENT,font=("Segoe UI",18,"bold"));total_label.pack(anchor="e",pady=8)
        def draw():
            tree.delete(*tree.get_children())
            for i,x in enumerate(self.cart):tree.insert("","end",iid=str(i),values=(x["name"],x["quantity"],x["unit_price"],x["unit_price"]*x["quantity"]))
            total_label.config(text=f'الإجمالي: {sum(x["unit_price"]*x["quantity"] for x in self.cart):,} دج')
        def add():
            code=scan.get().strip()
            if not code:return
            p=self.s.get_product_by_barcode(self.user,code)
            if not p:
                matches=self.s.list_products(self.user,code)
                p=next((x for x in matches if x["sku"].lower()==code.lower()),None)
            if not p:messagebox.showwarning("غير موجود","لم يتم العثور على المنتج. تحقق من الباركود أو الكود الداخلي.")
            else:
                item=next((x for x in self.cart if x["product_id"]==p["id"]),None)
                if item:item["quantity"]+=1
                else:self.cart.append({"product_id":p["id"],"name":p["name"],"quantity":1,"unit_price":p["sale_price"]})
                draw()
            scan.delete(0,"end");scan.focus_set()
        scan.bind("<Return>",lambda _:add());self.button(bar,"إضافة للفاتورة",add,True).pack(side="left")
        actions=tk.Frame(self.area,bg=BG);actions.pack(fill="x")
        def remove():
            if tree.selection():self.cart.pop(int(tree.selection()[0]));draw()
        def change_qty():
            if not tree.selection():return
            i=int(tree.selection()[0]);qty=simpledialog.askinteger("تعديل الكمية","الكمية الجديدة:",initialvalue=self.cart[i]["quantity"],minvalue=1,parent=self)
            if qty:self.cart[i]["quantity"]=qty;draw()
        def checkout():
            if not self.cart:messagebox.showwarning("تنبيه","الفاتورة فارغة.");return
            due=sum(x["unit_price"]*x["quantity"] for x in self.cart)
            data={"items":[dict(x) for x in self.cart],"total":due}
            self.dialog("إتمام البيع",[("paid","المبلغ المستلم",str(due),"text"),("discount","التخفيض","0","text"),("customer_id","رقم الزبون (مطلوب للبيع الآجل)","","text"),("payment_method","طريقة الدفع","نقدي","text")],
              lambda d:self.finish_sale(d,data,draw))
        self.button(actions,"حذف السطر",remove).pack(side="right",padx=3);self.button(actions,"تعديل الكمية",change_qty).pack(side="right",padx=3);self.button(actions,"إتمام البيع",checkout,True).pack(side="left")
        scan.focus_set()

    def finish_sale(self,cart,data,draw):
        cid=cart["customer_id"].strip()
        result=self.s.complete_sale(self.user,data["items"],int(cart["paid"]),int(cart["discount"]),int(cid) if cid else None,cart["payment_method"])
        self.cart=[];draw()
        receipt=self.make_receipt(result,data["items"])
        messagebox.showinfo("تم تسجيل البيع",f'الفاتورة: {result["invoice_no"]}\nالإجمالي: {result["total"]:,} دج\nالمدفوع: {result["paid"]:,} دج\nالمتبقي: {result["due"]:,} دج\nالباقي للزبون: {result["change"]:,} دج\n\nتم إنشاء نسخة HTML للطباعة: {receipt}')

    def make_receipt(self,result,items):
        rows="".join(f"<tr><td>{html.escape(x['name'])}</td><td>{x['quantity']}</td><td>{x['unit_price']}</td><td>{x['quantity']*x['unit_price']}</td></tr>" for x in items)
        page=f"""<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>فاتورة {result['invoice_no']}</title><style>body{{font-family:Arial;margin:30px;color:#111}}table{{width:100%;border-collapse:collapse}}td,th{{border:1px solid #aaa;padding:9px;text-align:right}}h1{{text-align:center}}@media print{{button{{display:none}}}}</style><h1>{html.escape(self.user['tenant_name'])}</h1><h3>فاتورة بيع: {result['invoice_no']}</h3><table><tr><th>المنتج</th><th>الكمية</th><th>السعر</th><th>الإجمالي</th></tr>{rows}</table><h3>المجموع: {result['total']:,} دج</h3><p>المدفوع: {result['paid']:,} دج — المتبقي: {result['due']:,} دج — الباقي: {result['change']:,} دج</p><button onclick="window.print()">طباعة الفاتورة</button></html>"""
        path=Path(tempfile.gettempdir())/("TASSIAR_"+result["invoice_no"]+".html");path.write_text(page,encoding="utf-8");webbrowser.open(path.as_uri());return str(path)

    def sales(self):
        self.clear_area();self.heading("الفواتير والمبيعات","عرض الفواتير المسجلة واستعراض تفاصيلها")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x");q=self.entry(bar);q.pack(side="right",fill="x",expand=True,ipady=8,padx=6)
        tree=self.table([("id","ID",45),("invoice_no","رقم الفاتورة",190),("created_at","التاريخ",150),("customer","الزبون",160),("total","الإجمالي",100),("paid","المدفوع",100),("due","المتبقي",100)],[])
        def load():
            tree.delete(*tree.get_children())
            for r in self.s.list_sales(self.user,q.get()):tree.insert("","end",iid=str(r["id"]),values=(r["id"],r["invoice_no"],r["created_at"],r["customer"],r["total"],r["paid"],r["due"]))
        def detail():
            if not tree.selection():return
            sid=int(tree.selection()[0]);items=self.s.sale_items(self.user,sid)
            messagebox.showinfo("تفاصيل الفاتورة","\n".join(f'{x["product_name"]} × {x["quantity"]} = {x["line_total"]} دج' for x in items))
        def return_item():
            if not tree.selection():messagebox.showwarning("تنبيه","حدد فاتورة أولاً.");return
            sid=int(tree.selection()[0]);items=self.s.sale_items(self.user,sid)
            if not items:messagebox.showwarning("تنبيه","لا توجد أصناف في الفاتورة.");return
            choices="\\n".join(f'كود المنتج {x["product_id"]}: {x["product_name"]} — الكمية {x["quantity"]}' for x in items)
            messagebox.showinfo("أصناف الفاتورة",choices)
            first=items[0]
            self.dialog("إرجاع صنف",[("product_id","رقم المنتج",str(first["product_id"]),"text"),("quantity","الكمية المرتجعة","1","text"),("reason","سبب الإرجاع","","text")],
                lambda d:(self.s.return_sale(self.user,sid,[{"product_id":int(d["product_id"]),"quantity":int(d["quantity"])}],d["reason"]),load()))
        self.button(bar,"بحث",load).pack(side="right");self.button(bar,"تفاصيل الفاتورة",detail,True).pack(side="left");self.button(bar,"إرجاع صنف",return_item).pack(side="left",padx=3);q.bind("<Return>",lambda _:load());load()

    def parties(self,kind):
        customer=kind=="customer";title="الزبائن" if customer else "الموردون"
        self.clear_area();self.heading(title,"إدارة بيانات الأطراف والأرصدة المستحقة")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x")
        q=self.entry(bar);q.pack(side="right",fill="x",expand=True,ipady=8,padx=6)
        tree=self.table([("id","ID",45),("name","الاسم",240),("phone","الهاتف",140),("address","العنوان",220),("balance","الرصيد",130)],[])
        def load():
            tree.delete(*tree.get_children())
            for r in self.s.list_parties(self.user,kind,q.get()):tree.insert("","end",iid=str(r["id"]),values=(r["id"],r["name"],r["phone"],r["address"],r["balance"]))
        def add():
            fields=[("name","الاسم","","text"),("phone","الهاتف","","text"),("address","العنوان","","text"),("opening_balance","الرصيد الافتتاحي","0","text")]
            self.dialog("إضافة "+("زبون" if customer else "مورد"),fields,lambda d:(self.s.add_party(self.user,kind,d["name"],d["phone"],d["address"],d["opening_balance"]),load()))
        def pay():
            if not tree.selection():return
            pid=int(tree.selection()[0])
            self.dialog("تسجيل تسديد",[("amount","المبلغ","0","text"),("method","طريقة الدفع","نقدي","text")],
              lambda d:(self.s.record_customer_payment(self.user,pid,int(d["amount"]),d["method"]) if customer else self.s.record_supplier_payment(self.user,pid,int(d["amount"]),d["method"]),load()))
        self.button(bar,"بحث",load).pack(side="right");self.button(bar,"إضافة",add,True).pack(side="left",padx=3);self.button(bar,"تسجيل تسديد",pay).pack(side="left",padx=3);load()

    def purchases(self):
        self.clear_area();self.heading("المشتريات","إنشاء فاتورة متعددة الأصناف وتحديث المخزون والأرصدة")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x")
        tree=self.table([("id","ID",45),("purchase_no","رقم الشراء",190),("created_at","التاريخ",150),("supplier","المورد",200),("total","الإجمالي",100),("paid","المدفوع",100),("due","المتبقي",100)],[])
        def load():
            tree.delete(*tree.get_children())
            for r in self.s.list_purchases(self.user):tree.insert("","end",iid=str(r["id"]),values=(r["id"],r["purchase_no"],r["created_at"],r["supplier"],r["total"],r["paid"],r["due"]))
        def add():
            products=self.s.list_products(self.user)
            if not products:messagebox.showwarning("تنبيه","أضف المنتجات أولاً.");return
            suppliers=self.s.list_parties(self.user,"supplier")
            w=tk.Toplevel(self);w.title("فاتورة شراء جديدة");w.geometry("850x700");w.configure(bg=PANEL);w.transient(self);w.grab_set()
            tk.Label(w,text="فاتورة شراء متعددة الأصناف",bg=PANEL,fg=TEXT,font=("Segoe UI",17,"bold")).pack(anchor="e",padx=20,pady=14)
            body=tk.Frame(w,bg=PANEL,padx=20);body.pack(fill="both",expand=True)
            product_map={f'{p["id"]} | {p["sku"]} | {p["name"]}':p for p in products}
            tk.Label(body,text="المنتج",bg=PANEL,fg=MUTED,anchor="e").pack(fill="x")
            product_var=tk.StringVar(value=next(iter(product_map)))
            product_box=ttk.Combobox(body,textvariable=product_var,values=list(product_map),state="readonly");product_box.pack(fill="x",ipady=6)
            qty=self.field(body,"الكمية","1");cost=self.field(body,"تكلفة الوحدة","0")
            items=[];cart=ttk.Treeview(body,columns=("name","qty","cost","total"),show="headings",height=8)
            for k,label in [("name","المنتج"),("qty","الكمية"),("cost","تكلفة الوحدة"),("total","الإجمالي")]:cart.heading(k,text=label);cart.column(k,anchor="e",width=150)
            cart.pack(fill="both",expand=True,pady=10)
            def add_line():
                try:
                    p=product_map[product_var.get()];q=int(qty.get());c=int(cost.get())
                    if q<=0 or c<0:raise ValueError("أدخل كمية موجبة وتكلفة صحيحة.")
                    existing=next((x for x in items if x["product_id"]==p["id"]),None)
                    if existing:
                        if existing["unit_cost"]!=c:raise ValueError("المنتج مضاف بسعر تكلفة مختلف. احذف السطر أولاً.")
                        existing["quantity"]+=q
                    else:items.append({"product_id":p["id"],"quantity":q,"unit_cost":c,"name":p["name"]})
                    cart.delete(*cart.get_children())
                    for i,x in enumerate(items):cart.insert("","end",iid=str(i),values=(x["name"],x["quantity"],x["unit_cost"],x["quantity"]*x["unit_cost"]))
                except (ValueError,KeyError) as e:messagebox.showerror("بيانات غير صحيحة",str(e),parent=w)
            self.button(body,"إضافة الصنف إلى الفاتورة",add_line,True).pack(anchor="e")
            def remove_line():
                if cart.selection():
                    items.pop(int(cart.selection()[0]));cart.delete(*cart.get_children())
                    for i,x in enumerate(items):cart.insert("","end",iid=str(i),values=(x["name"],x["quantity"],x["unit_cost"],x["quantity"]*x["unit_cost"]))
            self.button(body,"حذف الصنف المحدد",remove_line).pack(anchor="e",pady=4)
            supplier_values=["بدون مورد — شراء نقدي"]+[f'{x["id"]} | {x["name"]}' for x in suppliers]
            supplier=tk.StringVar(value=supplier_values[0])
            tk.Label(body,text="المورد",bg=PANEL,fg=MUTED,anchor="e").pack(fill="x",pady=(8,2))
            ttk.Combobox(body,textvariable=supplier,values=supplier_values,state="readonly").pack(fill="x",ipady=5)
            paid=self.field(body,"المبلغ المدفوع نقداً","0");discount=self.field(body,"التخفيض","0")
            def save():
                try:
                    if not items:raise BusinessError("أضف صنفاً واحداً على الأقل.")
                    sid=int(supplier.get().split("|",1)[0].strip()) if "|" in supplier.get() else None
                    self.s.create_purchase(self.user,[{k:x[k] for k in ("product_id","quantity","unit_cost")} for x in items],sid,int(paid.get()),int(discount.get()))
                    w.destroy();load()
                except (BusinessError,ValueError,TypeError) as e:messagebox.showerror("تعذر حفظ الفاتورة",str(e),parent=w)
            self.button(w,"حفظ فاتورة الشراء",save,True).pack(fill="x",padx=20,pady=14)
        self.button(bar,"تسجيل فاتورة شراء متعددة الأصناف",add,True).pack(side="left")
        load()

    def expenses(self):
        self.clear_area();self.heading("المصاريف","تسجيل المصاريف التشغيلية وربطها بالتقارير")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x")
        def add():
            fields=[("category","التصنيف","عام","text"),("description","الوصف","","text"),("amount","المبلغ","0","text"),("payment_method","طريقة الدفع","نقدي","text")]
            self.dialog("إضافة مصروف",fields,lambda d:(self.s.add_expense(self.user,d["category"],d["description"],int(d["amount"]),d["payment_method"]),load()))
        self.button(bar,"إضافة مصروف",add,True).pack(side="left")
        tree=self.table([("id","ID",45),("expense_date","التاريخ",160),("category","التصنيف",160),("description","الوصف",300),("amount","المبلغ",120),("payment_method","الدفع",100)],[])
        def load():
            tree.delete(*tree.get_children())
            for r in self.s.list_expenses(self.user):tree.insert("","end",iid=str(r["id"]),values=(r["id"],r["expense_date"],r["category"],r["description"],r["amount"],r["payment_method"]))
        load()

    def cash(self):
        self.clear_area();self.heading("الصندوق","فتح وردية نقدية ومطابقة الرصيد الفعلي")
        row=tk.Frame(self.area,bg=BG);row.pack(fill="x",pady=12)
        self.button(row,"فتح الصندوق",lambda:self.dialog("فتح الصندوق",[("opening","الرصيد الافتتاحي","0","text")],lambda d:(self.s.open_cash(self.user,int(d["opening"])),messagebox.showinfo("تم","تم فتح الصندوق."))),True).pack(side="right",padx=4)
        self.button(row,"إغلاق الصندوق ومطابقته",lambda:self.dialog("إغلاق الصندوق",[("closing","النقد الموجود فعلياً","0","text")],self.close_cash)).pack(side="right",padx=4)
        tk.Label(self.area,text="تُسجل المبيعات النقدية والمشتريات والمصاريف النقدية في حركة الصندوق عند وجود وردية مفتوحة.",bg=BG,fg=MUTED,anchor="e").pack(fill="x",pady=20)
    def close_cash(self,d):
        r=self.s.close_cash(self.user,int(d["closing"]))
        messagebox.showinfo("نتيجة المطابقة",f'الرصيد المتوقع: {r["expected"]:,} دج\nالفعلي: {r["closing"]:,} دج\nالفرق: {r["difference"]:,} دج')

    def reports(self):
        self.clear_area();self.heading("التقارير والأرباح","حدد الفترة؛ صافي الربح هنا تقدير تشغيلي قبل الضرائب والتكاليف غير المسجلة")
        form=tk.Frame(self.area,bg=BG);form.pack(fill="x")
        start=self.field(form,"من تاريخ (YYYY-MM-DD)","2000-01-01");end=self.field(form,"إلى تاريخ (YYYY-MM-DD)","2999-12-31")
        result=tk.Frame(self.area,bg=PANEL,padx=20,pady=20);result.pack(fill="x",pady=18)
        def run():
            try:
                d=self.s.report_summary(self.user,start.get(),end.get())
                for w in result.winfo_children():w.destroy()
                labels=[("عدد الفواتير",d["invoices"]),("إجمالي المبيعات",d["gross_sales"]),("المرتجعات",d["returns"]),("صافي المبيعات",d["revenue"]),("تكلفة البضاعة المباعة",d["cost_of_goods"]),("مجمل الربح",d["gross_profit"]),("المصاريف المسجلة",d["expenses"]),("صافي الربح التقديري",d["estimated_net_profit"]),("المبالغ المحصلة",d["collected"]),("المشتريات",d["purchases"])]
                for i,(k,v) in enumerate(labels):
                    tk.Label(result,text=k,bg=PANEL,fg=MUTED).grid(row=i//2,column=1-i%2,sticky="e",padx=18,pady=9)
                    tk.Label(result,text=f"{v:,}"+(" دج" if isinstance(v,int) else ""),bg=PANEL,fg=ACCENT,font=("Segoe UI",13,"bold")).grid(row=i//2,column=1-i%2,sticky="w",padx=18,pady=9)
                self.report_data=d
            except (BusinessError,ValueError) as e:messagebox.showerror("خطأ",str(e))
        self.button(form,"إنشاء التقرير",run,True).pack(anchor="w",pady=8);self.report_data=None

    def users(self):
        self.clear_area();self.heading("المستخدمون والصلاحيات","المدير يدير الحسابات؛ لا تشارك حساب المدير مع البائعين")
        bar=tk.Frame(self.area,bg=BG);bar.pack(fill="x")
        tree=self.table([("id","ID",45),("username","اسم المستخدم",160),("full_name","الاسم",220),("role","الدور",130),("active","نشط",80)],[])
        def load():
            tree.delete(*tree.get_children())
            for r in self.s.list_users(self.user):tree.insert("","end",iid=str(r["id"]),values=(r["id"],r["username"],r["full_name"],r["role"],"نعم" if r["active"] else "لا"))
        def add():
            self.dialog("إضافة مستخدم",[("username","اسم المستخدم","","text"),("full_name","الاسم الكامل","","text"),("password","كلمة المرور — 12 حرفاً على الأقل","","password"),("role","الدور (manager/seller/stock/accountant)","seller","text")],lambda d:(self.s.create_user(self.user,d["username"],d["full_name"],d["password"],d["role"]),load()))
        def toggle():
            if not tree.selection():return
            uid=int(tree.selection()[0])
            if uid==self.user["id"]:messagebox.showwarning("تنبيه","لا يمكنك تعطيل حسابك الحالي.");return
            current=self.s.list_users(self.user);row=next(x for x in current if x["id"]==uid)
            self.s.set_user_active(self.user,uid,not bool(row["active"]));load()
        self.button(bar,"إضافة مستخدم",add,True).pack(side="left",padx=3);self.button(bar,"تفعيل / تعطيل",toggle).pack(side="left",padx=3);load()


    def password_change(self):
        self.dialog("تغيير كلمة المرور",[("current","كلمة المرور الحالية","","password"),("new","كلمة المرور الجديدة — 12 حرفاً على الأقل","","password"),("confirm","تأكيد كلمة المرور الجديدة","","password")],
            lambda d:self._save_password(d))
    def _save_password(self,data):
        if data["new"]!=data["confirm"]:raise BusinessError("تأكيد كلمة المرور غير مطابق.")
        self.s.change_password(self.user,data["current"],data["new"])
        messagebox.showinfo("تم","تم تغيير كلمة المرور بنجاح.")
    def audit_view(self):
        self.clear_area();self.heading("سجل التدقيق","تسجيل العمليات المهمة داخل المؤسسة")
        rows=self.s.audit_history(self.user)
        self.table([("id","ID",45),("created_at","التاريخ",160),("username","المستخدم",120),("action","العملية",160),("entity","الوحدة",120),("entity_id","رقم السجل",90),("details","التفاصيل",220)],rows)

    def backups(self):
        self.clear_area();self.heading("النسخ الاحتياطي والاستعادة","النسخ مشفر بكلمة مرور مستقلة؛ احتفظ بها خارج الجهاز")
        self.button(self.area,"إنشاء نسخة احتياطية مشفرة",self.backup_create,True).pack(anchor="e",pady=8)
        self.button(self.area,"استعادة نسخة احتياطية",self.backup_restore).pack(anchor="e",pady=8)
        tk.Label(self.area,text="تحذير: الاستعادة تستبدل قاعدة البيانات الحالية. أنشئ نسخة من الحالة الحالية أولاً.",bg=BG,fg=RED,anchor="e").pack(fill="x",pady=16)
    def backup_create(self):
        path=filedialog.asksaveasfilename(defaultextension=".tassiar",filetypes=[("TASSIAR encrypted backup","*.tassiar")])
        if not path:return
        password=simpledialog.askstring("تشفير النسخة","أدخل كلمة مرور قوية من 12 حرفاً على الأقل:",show="•",parent=self)
        if not password:return
        try:create_encrypted_backup(self.db.path,path,password,self.db.key);messagebox.showinfo("تم","تم إنشاء النسخة الاحتياطية المشفرة.")
        except Exception as e:messagebox.showerror("فشل النسخ",str(e))
    def backup_restore(self):
        path=filedialog.askopenfilename(filetypes=[("TASSIAR encrypted backup","*.tassiar")])
        if not path:return
        if not messagebox.askyesno("تأكيد الاستعادة","سيتم استبدال قاعدة البيانات الحالية. هل أنشأت نسخة احتياطية منها؟"):return
        password=simpledialog.askstring("فك التشفير","أدخل كلمة مرور النسخة:",show="•",parent=self)
        if not password:return
        try:
            restore_encrypted_backup(path,self.db.path,password,self.db.key)
            messagebox.showinfo("تم","تمت الاستعادة. أعد تشغيل البرنامج.");self.destroy()
        except Exception as e:messagebox.showerror("فشل الاستعادة",str(e))

