"""Маска. Интерфейс не записывает исходный текст или соответствие меток."""
import sys
import time
import threading
import queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from engine import Session, MODES, LABELS, MAX_LENGTH
from people import ner_available, ner_status
from documents import load_text, save_text
from wordlayout import read_layout
from review11 import URGENT

BG, CARD, INK, MUTED, LINE = "#F2F5F8","#FFFFFF","#182E42","#52697D","#D2DEE7"
TEAL, DARK, MINT, PALE = "#006E64","#00584F","#D5F4EA","#E9EFF5"
GOLD, HONEY = "#824F06","#FFE7AD"
FONT = "Segoe UI"
EXAMPLE = ("Я, Сергей Данилович Шатров, прошу исправить анкету. "
           "Дата рождения — 2002.05.14. Дата зачисления — 01.09.2021.\n\n"
           "Передайте ответ Аглае Евгеньевне до 6 ноября.\n"
           "Адрес — г. Озёроград, ул. Лесных Камней, д. 8, кв. 23.\n\n"
           "Телефон +7 (000) 123-45-67. Почта s.shatrov@example.org.\n"
           "Личный код 0000 1111 2222 3333. Псевдоним @demo_mask.")
HELP = """1. Вставьте текст слева или нажмите «Открыть». Для знакомства с программой используйте вымышленный пример.

2. Выберите режим и нажмите «Обработать» (Ctrl+Enter). В гибридном режиме имена дополнительно ищет локальная модель Natasha. В старых режимах A, B, C нет отдельных категорий ИНН и 16-значных кодов.

3. Зелёным отмечены замены. Розовые подсказки требуют внимания в первую очередь, жёлтые помогают уточнить контекст. Кнопка «Далее» ведёт по подсказкам в порядке приоритета. Даже если подсказок нет, проверьте весь текст.

4. Выделите текст слева и нажмите «Скрыть». Для восстановления нажмите на метку справа и выберите «Вернуть». Кнопка «Отменить» отменяет последнее ручное действие. Изменение исходника сбрасывает разметку. Правки вносите до экспорта.

5. В DOCX текст колонтитулов показан после основного текста. Сохраняются абзацы, таблицы, выделения и колонтитулы. При многострочной замене метка ставится в начале, а переносы сохраняются. Для сохранения вёрстки используйте «Скрыть» без прямой правки исходника. Картинки, адреса ссылок, сноски и вложения не переносятся.

Программа не отправляет текст в сеть. При копировании действует системный буфер обмена. Маскирование может пропустить данные и не гарантирует анонимности."""


def label(parent, text, color=INK, size=10, bold=False, **kw):
    return tk.Label(parent, text=text, font=(FONT,size,"bold" if bold else "normal"),
                    fg=color,bg=parent["bg"],bd=0, **kw)


def button(parent, title, action, style="soft", small=False):
    bg,fg,hover = {"primary":(TEAL,CARD,DARK), "soft":(PALE,INK,"#DCE5EE"),
                   "link":(parent["bg"],TEAL,MINT), "warn":(HONEY,GOLD,"#FFDC8E")}[style]
    w=tk.Button(parent,text=title,command=action,font=(FONT, 10, "bold" if not small else "normal"),
                bg=bg,fg=fg,relief="flat",borderwidth=0,cursor="hand2",
                activebackground=hover,activeforeground=fg,highlightthickness=0,
                disabledforeground="#91A2B0",padx=9 if small else 15,pady=5 if small else 8)
    w.bind("<Enter>",lambda _: w.config(bg=hover) if w["state"]!="disabled" else None)
    w.bind("<Leave>",lambda _: w.config(bg=bg))
    return w


def panel(parent):
    return tk.Frame(parent,bg=CARD,highlightbackground=LINE,highlightthickness=1)


def logo(master):
    icon = tk.Canvas(master, width=38,height=38,bg=CARD,bd=0,highlightthickness=0)
    icon.create_polygon(19,1,35,7,35,19,32,26,26,32,19,37,12,32,6,26,3,19,3,7,
                        fill=TEAL,outline="")
    for x,y,z in ((10,12,28),(10,18,22),(10,24,18)):
        icon.create_line(x,y,z,y,fill=CARD,width=3,capstyle="round")
    icon.create_line(27,18,28,18,width=3,fill="#83E8C8",capstyle="round")
    return icon


def read(w):
    return w.get("1.0","end-1c")


def write(w, value, locked=False):
    w.config(state="normal")
    w.delete("1.0","end")
    w.insert("1.0",value)
    w.edit_reset()
    w.edit_modified(False)
    if locked:
        w.config(state="disabled")


def at(offset):
    return f"1.0 + {offset} chars"


def offset(w, index):
    # В Tcl 8.6 индексы строки для emoji могут занимать две единицы.
    return len(w.get("1.0",index))


class App:
    def __init__(self, root):
        self.root = root
        self.session = self.result = None
        self.busy = False
        self.elapsed = 0
        self.flag = -1
        self.filename = ""
        self.layout=None
        self.modes = [k for k in ("R","D","C","B","A") if k!="D" or ner_available()]
        self.cache = {}
        self.manual = []
        root.title("Маска 1.2  •  Обработка персональных данных")
        root.configure(bg=BG)
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        root.geometry(f"{min(1210,sw-42)}x{min(790,sh-100)}")
        root.minsize(min(930,sw-42),min(570,sh-90))
        root.option_add("*TCombobox*Listbox.font",(FONT,10))
        top=tk.Frame(root,bg=CARD,padx=24,pady=13)
        top.pack(fill="x")
        logo(top).pack(side="left")
        label(top,"Маска",size=17,bold=True).pack(side="left",padx=(10,18))
        label(top,"Маскирование персональных данных",MUTED,11).pack(side="left")
        button(top,"Справка",self.help,"soft",True).pack(side="right")
        label(top,"●   Обработка на устройстве",TEAL,10).pack(side="right",padx=18)
        tk.Frame(root,bg=LINE,height=1).pack(fill="x")
        body=tk.Frame(root,bg=BG,padx=22,pady=15)
        body.pack(fill="both",expand=True)
        controls=tk.Frame(body,bg=BG)
        controls.pack(fill="x")
        label(controls,"Режим",INK,10,True).pack(side="left")
        self.mode=ttk.Combobox(controls,state="readonly",font=(FONT,11),width=21,
                               values=[MODES[k] for k in self.modes])
        self.mode.current(0)
        self.mode.pack(side="left",padx=(10,16),ipady=4)
        self.mode.bind("<<ComboboxSelected>>",self.mode_changed)
        self.runbutton=button(controls,"Обработать",self.process,"primary")
        self.runbutton.pack(side="right")
        label(controls,"Ctrl + Enter",MUTED,9).pack(side="right",padx=13)
        self.summary=button(controls,"Статистика",self.stats,"soft",True)
        self.summary.pack(side="left")
        self.filters=panel(body)
        self.filters.pack(fill="x",pady=(13,12))
        self.variables, self.boxes = {},{}
        for n,(k,title) in enumerate(LABELS.items()):
            self.variables[k]=tk.BooleanVar(value=True)
            box=tk.Checkbutton(self.filters,text=title,variable=self.variables[k],bg=CARD,fg=INK,
                     activebackground=CARD,font=(FONT,10),cursor="hand2",padx=0,pady=7,
                     command=self.filter,highlightthickness=0)
            box.grid(row=0,column=n,padx=3,sticky="w")
            self.filters.columnconfigure(n,weight=1)
            self.boxes[k]=box
        self.filters.bind("<Configure>", self.wrap_filters)
        self.status=label(body,"",MUTED,10,anchor="w")
        self.status.pack(side="bottom",fill="x",pady=(8,0))
        self.notice=tk.Frame(body,bg=BG)
        self.notice.pack(side="bottom",fill="x",pady=(10,0))
        label(self.notice,"■  Скрыто",TEAL,10,True).pack(side="left")
        label(self.notice,"■  В первую очередь","#A4314A",10,True).pack(side="left",padx=16)
        label(self.notice,"■  Уточнить",GOLD,10,True).pack(side="left")
        label(self.notice,"Перед передачей сверьте весь результат с оригиналом.",MUTED,10).pack(side="right")
        panes=tk.Frame(body,bg=BG)
        panes.pack(fill="both",expand=True)
        panes.rowconfigure(0,weight=1)
        for n in range(2):
            panes.columnconfigure(n,weight=1,uniform="same")
        self.source=self.editor(panes,False)
        self.output=self.editor(panes,True)
        self.source.bind("<<Modified>>",self.edited)
        if sys.platform=="win32":
            self.source.bind("<Control-KeyPress>",self.shortcut)
        self.output.bind("<ButtonRelease-1>",self.pick_marker)
        self.source.bind("<ButtonRelease-1>",self.pick_source)
        root.bind("<Control-Return>",lambda _: self.process())
        root.bind("<Control-o>",lambda _: self.open_file())
        root.bind("<Control-s>",lambda _: self.save())
        root.bind("<F1>",lambda _: self.help())
        self.reset("Вставьте текст, откройте файл или нажмите «Пример».")
        self.source.focus_set()

    def shortcut(self,event):
        # Аппаратные коды Windows не зависят от русской или латинской раскладки.
        if event.state & 0x20000:
            return
        if event.keycode==65:
            self.source.tag_add("sel","1.0","end-1c")
            return "break"
        action={86:"<<Paste>>",67:"<<Copy>>",88:"<<Cut>>",90:"<<Undo>>",89:"<<Redo>>"}.get(event.keycode)
        if action:
            self.source.event_generate(action)
            return "break"

    def wrap_filters(self, event):
        req=sum(w.winfo_reqwidth()+12 for w in self.boxes.values())
        cols=len(self.boxes) if event.width>=req else 5
        for n,w in enumerate(self.boxes.values()):
            w.grid_configure(row=n//cols,column=n%cols)
            self.filters.columnconfigure(n,weight=int(n<cols))

    def editor(self, panes, right):
        frame=panel(panes)
        frame.grid(row=0,column=int(right),sticky="nsew",padx=(6,0) if right else (0,6))
        bar=tk.Frame(frame,bg=CARD,padx=10,pady=10)
        bar.pack(fill="x")
        label(bar, "Результат" if right else "Исходный текст",INK,12,True).pack(side="left",padx=4)
        if right:
            self.save_btn=button(bar,"Сохранить",self.save,"primary",True)
            self.copy_btn=button(bar,"Копировать",self.copy,"soft",True)
            self.save_btn.pack(side="right")
            self.copy_btn.pack(side="right",padx=7)
        else:
            self.load_btn=button(bar,"Открыть",self.open_file,"soft",True)
            self.load_btn.pack(side="right")
            self.demo_btn=button(bar,"Пример",self.example,"link",True)
            self.demo_btn.pack(side="right",padx=5)
        tk.Frame(frame,bg=LINE,height=1).pack(fill="x")
        foot=tk.Frame(frame,bg=CARD,padx=10,pady=10)
        foot.pack(side="bottom",fill="x")
        tk.Frame(frame,bg=LINE,height=1).pack(side="bottom",fill="x")
        if right:
            self.next_btn=button(foot,"Далее  →",self.next_flag,"soft",True)
            self.next_btn.pack(side="right")
            self.counts=label(foot,"",TEAL,10,True)
            self.counts.pack(side="left",padx=3)
            self.pending=label(foot,"",GOLD,10)
            self.pending.pack(side="left",padx=12)
        else:
            for title,cmd in [("Скрыть",self.hide),("Вернуть",self.restore),("Отменить",self.undo)]:
                b=button(foot,title,cmd,"soft",True)
                b.pack(side="left",padx=(0,5))
                self.manual.append(b)
            self.clear_btn=button(foot,"Очистить",self.clear,"link",True)
            self.clear_btn.pack(side="right")
        field=tk.Frame(frame,bg=CARD)
        field.pack(fill="both",expand=True)
        scroll=ttk.Scrollbar(field,orient="vertical")
        t=tk.Text(field,wrap="word",width=1,height=2,bd=0,highlightthickness=0,undo=not right,
                  fg=INK,bg=CARD,font=(FONT,12),padx=16,pady=15,spacing2=4,spacing3=6,
                  exportselection=False,insertbackground=TEAL,selectbackground="#356596",
                  selectforeground=CARD,inactiveselectbackground="#356596",yscrollcommand=scroll.set)
        scroll.config(command=t.yview)
        scroll.pack(side="right",fill="y")
        t.pack(fill="both",expand=True)
        t.tag_configure("hit",background=MINT,foreground=DARK)
        t.tag_configure("flag",background=HONEY,foreground=GOLD,underline=True)
        t.tag_configure("urgent",background="#FFDAE0",foreground="#8E2139",underline=True)
        t.tag_raise("sel")
        prompt=label(field, "Здесь появится текст с заменами" if right else "Введите или вставьте текст…",MUTED,11)
        prompt.bind("<Button-1>",lambda _: t.focus_set())
        if right:
            self.out_hint=prompt
        else:
            self.in_hint=prompt
        menu=tk.Menu(t,tearoff=False)
        if not right:
            menu.add_command(label="Вставить",command=lambda:t.event_generate("<<Paste>>"))
            menu.add_command(label="Скрыть выделение",command=self.hide)
            menu.add_command(label="Вернуть выделение",command=self.restore)
        menu.add_command(label="Выделить всё",command=lambda: t.tag_add("sel","1.0","end-1c"))
        if right:
            menu.add_command(label="Копировать результат",command=self.copy)
        t.bind("<Button-3>",lambda e: menu.tk_popup(e.x_root,e.y_root))
        return t

    def current(self):
        return self.modes[self.mode.current()]

    def controls(self):
        active=self.result is not None and not self.busy
        for w in [self.runbutton,self.load_btn,self.demo_btn,self.clear_btn]:
            w.config(state="disabled" if self.busy else "normal")
        self.runbutton.config(text="Обработка…" if self.busy else "Обработать")
        self.mode.config(state="disabled" if self.busy else "readonly")
        self.source.config(state="disabled" if self.busy else "normal")
        for k,b in self.boxes.items():
            legacy=k in ("INN","CODE") and self.current() in "ABC"
            b.config(state="disabled" if self.busy or legacy else "normal",
                     text=LABELS[k]+(" (нет)" if legacy else ""))
        for w in [self.save_btn,self.copy_btn,self.summary]+self.manual:
            w.config(state="normal" if active else "disabled")
        if active and not self.session.actions:
            self.manual[-1].config(state="disabled")
        self.next_btn.config(state="normal" if active and self.result.flags else "disabled")

    def reset(self, msg, keep=False):
        if not keep:
            self.cache.clear()
        self.session=self.result=None
        self.flag=-1
        for tag in ("hit","flag","urgent"):
            self.source.tag_remove(tag,"1.0","end")
        write(self.output,"",True)
        self.out_hint.place(x=15,y=15)
        if not read(self.source):
            self.in_hint.place(x=15,y=15)
        else:
            self.in_hint.place_forget()
        self.counts.config(text="Нет результата",fg=MUTED)
        self.pending.config(text="")
        self.status.config(text=msg,fg=MUTED)
        self.controls()

    def edited(self,_):
        if self.source.edit_modified():
            self.source.edit_modified(False)
            self.reset(f"Знаков в исходнике — {len(read(self.source))}. Для обновления нажмите «Обработать».")
            if self.layout and self.layout.text!=read(self.source):
                self.status.config(text="Исходник изменён. Для сохранения вёрстки Word отмените ввод (Ctrl+Z). Маскируйте кнопкой «Скрыть».")

    def mode_changed(self,_):
        mode=self.current()
        if mode in self.cache:
            self.session,self.elapsed=self.cache[mode]
            self.filter()
        else:
            self.reset("Выбран другой режим. Нажмите «Обработать».",True)

    def process(self):
        if self.busy:
            return
        t=read(self.source)
        if not t.strip() or len(t)>MAX_LENGTH:
            self.status.config(text="Введите от 1 до 100 000 знаков.")
            return
        mode=self.current()
        if mode in self.cache and self.cache[mode][0].source==t:
            self.mode_changed(None)
            return
        self.busy=True
        self.reset("Идёт локальная обработка. При первом запуске модель загружается с диска.",True)
        q=queue.Queue()
        def work():
            start=time.perf_counter()
            try:
                q.put((Session(t,mode),time.perf_counter()-start))
            except Exception as exc:
                q.put((None,str(exc) if isinstance(exc,(ValueError,RuntimeError)) else
                       "Не удалось обработать текст. Попробуйте другой режим или разделите текст."))
        def poll():
            try:
                session,dt=q.get_nowait()
            except queue.Empty:
                self.root.after(35,poll)
                return
            self.busy=False
            if session is None:
                self.reset(dt,True)
                messagebox.showerror("Обработка",dt,parent=self.root)
            elif t!=read(self.source):
                self.reset("Исходник изменился. Повторите обработку.")
            else:
                self.session,self.elapsed=session,dt
                self.cache[mode]=(session,dt)
                self.filter()
        threading.Thread(target=work,daemon=True).start()
        self.root.after(35,poll)

    def filter(self):
        if self.session:
            self.session.enabled={k for k,v in self.variables.items() if v.get()}
            self.show()

    def show(self):
        result=self.result=self.session.render(keep_breaks=bool(self.layout and self.layout.text==self.session.source))
        self.flag=-1
        self.out_hint.place_forget()
        view=self.output.yview()[0]
        write(self.output,result.text,True)
        self.output.yview_moveto(view)
        for w in (self.source,self.output):
            for tag in ("hit","flag","urgent","sel"):
                w.tag_remove(tag,"1.0","end")
        for item in result.items:
            self.source.tag_add("hit",at(item.start),at(item.end))
            self.output.tag_add("hit",at(item.left),at(item.right))
        for w,flags in [(self.source,result.source_flags),(self.output,result.flags)]:
            for a,b,msg in flags:
                w.tag_add("urgent" if msg.startswith(URGENT) else "flag",at(a),at(b))
        self.counts.config(text=f"Скрыто  {len(result.items)}",fg=TEAL)
        self.pending.config(text=f"Проверить  {len(result.flags)}" + (f"   •   важных  {result.urgent}" if result.urgent else ""),
                            fg="#A4314A" if result.urgent else GOLD)
        self.controls()
        self.status.config(fg=MUTED,text=("DOCX   ·   " if self.layout and self.layout.text==self.session.source else "")+
            f"Знаков — {len(self.session.source)}   ·   "
            f"Поиск — {self.elapsed*1000:.1f} мс   ·   Выделите пропуск слева или нажмите на метку справа для возврата.")

    def select(self,field,a,b):
        field.tag_remove("sel","1.0","end")
        field.tag_add("sel",at(a),at(b))
        field.mark_set("insert",at(a))
        field.see(at(a))

    def pick_marker(self,e):
        if not self.result:
            return
        i=offset(self.output,f"@{e.x},{e.y}")
        for x in self.result.items:
            if x.left<=i<x.right:
                self.select(self.source,x.start,x.end)
                self.status.config(text="Нажмите «Вернуть», чтобы снять эту замену.")
                return

    def pick_source(self,e):
        if not self.result or self.source.tag_ranges("sel"):
            return
        i=offset(self.source,f"@{e.x},{e.y}")
        for x in self.result.items:
            if x.start<=i<x.end:
                self.select(self.source,x.start,x.end)
                self.output.see(at(x.left))
                return

    def next_flag(self):
        if self.result and self.result.flags:
            n=len(self.result.flags)
            self.flag=(self.flag+1)%n
            a,b,msg=self.result.source_flags[self.flag]
            self.select(self.source,a,b)
            self.output.see(at(self.result.flags[self.flag][0]))
            self.status.config(text=f"{self.flag+1} из {n}   ·   {msg}. Если фрагмент личный, нажмите «Скрыть».",
                               fg="#A4314A" if msg.startswith(URGENT) else MUTED)

    def change(self, hide):
        if not self.session or self.busy:
            return
        sel=self.source.tag_ranges("sel")
        if len(sel)!=2:
            self.status.config(text="Сначала выделите фрагмент слева или нажмите на метку справа.")
            return
        a,b=[offset(self.source,i) for i in sel]
        if self.layout:
            while a<b and self.session.source[a] in "\t\n":
                a+=1
        try:
            self.session.change(a,b,hide)
        except ValueError as exc:
            self.status.config(text=str(exc))
            return
        self.show()
        delta=0
        for x in self.result.items:
            if x.end<=a:
                delta=x.right-x.end
        self.output.see(at(a+delta))

    def hide(self):
        self.change(True)

    def restore(self):
        self.change(False)

    def undo(self):
        if self.session:
            self.session.undo()
            self.show()

    def load(self,t,name,layout=None):
        if self.busy:
            return False
        if read(self.source).strip() and not messagebox.askyesno("Сменить текст",
              "Убрать текущий текст и все ручные решения из окна?",parent=self.root):
            return False
        self.filename=name
        self.layout=layout
        write(self.source,t)
        self.reset(f"{name}   ·   {len(t)} знаков. Нажмите «Обработать»." if name else "Вставьте текст или откройте файл.")
        self.source.focus_set()
        return True

    def clear(self):
        self.load("","")

    def example(self):
        if self.load(EXAMPLE,"Вымышленный пример"):
            self.process()

    def open_file(self):
        if self.busy:
            return
        path=filedialog.askopenfilename(filetypes=[("Документы","*.txt *.docx"),("Word","*.docx"),("Текст","*.txt")])
        if not path:
            return
        try:
            layout=read_layout(path) if path.lower().endswith(".docx") else None
            t=layout.text if layout else load_text(path)
        except Exception as exc:
            messagebox.showerror("Не удалось прочитать файл",str(exc),parent=self.root)
            return
        if self.load(t,Path(path).name,layout) and layout:
            self.status.config(text=layout.notes)

    def ready(self):
        if self.busy or not self.result or read(self.source)!=self.session.source:
            return False
        n=len(self.result.flags)
        if n or not self.result.items or len(self.session.enabled)!=len(LABELS):
            msg=(f"Подсказок для проверки — {n}. Замен — {len(self.result.items)}.\n"
                 + ("Часть категорий отключена.\n" if len(self.session.enabled)!=len(LABELS) else "")
                 + "В тексте могут оставаться личные данные. Вы проверили результат целиком?")
            return messagebox.askyesno("Проверка результата",msg,parent=self.root,default="no")
        return True

    def save(self):
        if not self.ready():
            return
        formats=[("Текст UTF-8","*.txt"),("Документ Word","*.docx")]
        if self.layout:
            formats.reverse()
        path=filedialog.asksaveasfilename(defaultextension=".docx" if self.layout else ".txt",
            initialfile="Результат",filetypes=formats)
        if path:
            try:
                if self.layout and path.lower().endswith(".docx"):
                    if self.layout.text==self.session.source:
                        self.layout.export(path,self.result)
                    elif messagebox.askyesno("Текст изменён",
                            "Сохранить новый DOCX без исходной вёрстки? Для переноса оформления вернитесь к исходнику и используйте «Скрыть».",
                            default="no",parent=self.root):
                        save_text(path,self.result.text)
                    else:
                        return
                else:
                    save_text(path,self.result.text)
            except FileExistsError:
                messagebox.showwarning("Файл уже существует","Выберите новое имя. Существующие файлы сохраняются без изменений.",parent=self.root)
            except (OSError,ValueError) as exc:
                messagebox.showerror("Не удалось сохранить файл",str(exc),parent=self.root)
            else:
                self.status.config(text="Создан новый файл «"+Path(path).name+"».")

    def copy(self):
        if self.ready():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.result.text)
            self.status.config(text="Текст скопирован в системный буфер обмена.")

    def stats(self):
        if not self.result:
            return
        res=self.result
        summary=[f"{v}    {res.counts[k]}" for k,v in (LABELS|{"MANUAL":"Вручную"}).items()]
        nums=[x for x in res.items if x.label in ("INN","SNILS")]
        messagebox.showinfo("Статистика",MODES[self.current()]+"\n\n"+"\n".join(summary)+
            f"\n\nВсего замен    {len(res.items)}\nПодсказок    {len(res.flags)}\nИз них приоритетных    {res.urgent}"
            f"\n\nПроверка контрольных цифр ИНН и СНИЛС\nСовпадают    {sum(x.checksum is True for x in nums)}"
            f"\nНе совпадают    {sum(x.checksum is False for x in nums)}"
            f"\nБез проверки    {sum(x.checksum is None for x in nums)}"
            "\n\nНесовпадение не отменяет маскирование.",parent=self.root)

    def help(self):
        messagebox.showinfo("Маска 1.2   ·   Справка",HELP+"\n\n"+ner_status()+".",parent=self.root)


def main():
    if sys.platform=="win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk()
    root.withdraw()
    # Для небольших экранов ограничиваем масштаб, оставляя поля доступными.
    root.tk.call("tk","scaling",min(float(root.tk.call("tk","scaling")),root.winfo_screenwidth()/690,1.78))
    icon=Path(__file__).with_name("mask.ico")
    if sys.platform=="win32" and icon.is_file():
        root.iconbitmap(str(icon))
    app=App(root)
    if "--verify" in sys.argv:
        try:
            if app.current()!="R" or "D" not in app.modes:
                return 2
            app.mode.current(app.modes.index("D"))
            app.example()
            start=time.monotonic()
            while app.busy and time.monotonic()-start<60:
                root.update()
                time.sleep(0.01)
            if (not app.result or "Шатров" in app.result.text or "[ТЕЛ_1]" not in app.result.text
                or "[КОД_1]" not in app.result.text or "[ДАТА_1]" not in app.result.text):
                return 3
            app.next_flag()
            if app.source.get("sel.first","sel.last")!="@demo_mask":
                return 6
            app.hide()
            if "[СКРЫТО_1]" not in app.result.text:
                return 4
            app.undo()
            return 0 if "@demo_mask" in app.result.text else 5
        finally:
            root.destroy()
    root.deiconify()
    root.mainloop()
    return 0


if __name__=="__main__":
    sys.exit(main())
