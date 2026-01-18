import tkinter as tk
from tkinter import ttk
import calendar
import datetime as dt
import typing as t

from ..config import RU_MONTHS, DATE_FMT

class AutoFilterCombobox(ttk.Combobox):
    def __init__(self, master, values: list[str], **kw):
        super().__init__(master, values=values, **kw)
        self._all = list(values)
        self.bind("<KeyRelease>", self._on_key)
        
    def set_values(self, values: list[str]):
        self._all = list(values)
        self["values"] = values
        
    def _on_key(self, _):
        if str(self["state"]) == "readonly": return
        text = self.get().lower()
        self["values"] = [v for v in self._all if text in v.lower()] if text else self._all

class SuggestEntry(ttk.Entry):
    """Lightweight typeahead without focus jumping."""
    def __init__(self, master, values=None, on_select=None, **kwargs):
        self.var = kwargs.get("textvariable") or tk.StringVar()
        kwargs["textvariable"] = self.var
        super().__init__(master, **kwargs)
        self._all = list(values or [])
        self._on_select = on_select
        self._updating = False
        self._popup = tk.Toplevel(self)
        self._popup.withdraw()
        self._popup.overrideredirect(True)
        try: self._popup.attributes("-topmost", True)
        except Exception: pass
        
        frame = ttk.Frame(self._popup, borderwidth=1, relief="solid")
        frame.pack(fill=tk.BOTH, expand=True)
        self._list = tk.Listbox(frame, height=8, activestyle="dotbox")
        scr = ttk.Scrollbar(frame, orient="vertical", command=self._list.yview)
        self._list.configure(yscrollcommand=scr.set)
        self._list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scr.pack(side=tk.RIGHT, fill=tk.Y)
        
        # binds
        self.bind("<KeyRelease>", self._on_ke, add="+")
        self.bind("<Down>", self._down, add="+")
        self.bind("<Up>", self._up, add="+")
        self.bind("<Return>", self._enter, add="+")
        self.bind("<Escape>", lambda e: self.hide(), add="+")
        self._list.bind("<ButtonRelease-1>", self._click)
        self._list.bind("<Return>", self._enter_list)
        self.bind("<FocusOut>", lambda e: self.after(80, self._hide_if_lost))
        self._list.bind("<FocusOut>", lambda e: self.after(80, self._hide_if_lost))
        self.bind("<Destroy>", lambda e: (self._popup.destroy() if self._popup and self._popup.winfo_exists() else None))

    def set_values(self, values: list[str]):
        self._updating = True
        self._all = list(values)
        self.hide()
        self._updating = False

    def show(self):
        if not self._list.size(): return
        self.update_idletasks()
        x, y, w = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height(), self.winfo_width()
        self._popup.geometry(f"{w}x200+{x}+{y}")
        self._popup.deiconify()
        try: self._popup.lift()
        except Exception: pass
        
    def hide(self):
        if self._popup.winfo_viewable(): self._popup.withdraw()
        
    def _hide_if_lost(self):
        try: focus = self.focus_get()
        except Exception: focus = None
        if focus not in (self, self._list): self.hide()
        
    def _fill(self, items):
        self._list.delete(0, tk.END)
        for it in items: self._list.insert(tk.END, it)
        if items: 
            self._list.selection_clear(0, tk.END)
            self._list.activate(0)
            self._list.selection_set(0)
            
    def _cur(self):
        try:
            idx = self._list.curselection()
            return self._list.get(idx[0]) if idx else None
        except Exception:
            return None

    # events
    def _on_ke(self, e):
        if e.keysym in ("Up","Down","Return","Escape"): return
        typed = (self.var.get() or "").strip().lower()
        items = [v for v in self._all if typed in v.lower()] if typed else self._all
        self._fill(items)
        if items and typed and not self._updating and self.winfo_viewable() and self.focus_get() is self: 
            self.show()
        else: 
            self.hide()
            
    def _down(self, _):
        if not self._popup.winfo_viewable(): 
            self._on_ke(_)
            self.show()
        else:
            try:
                cur = self._list.curselection()
                idx = (cur[0]+1) if cur else 0
                if idx < self._list.size():
                    self._list.selection_clear(0, tk.END)
                    self._list.selection_set(idx)
                    self._list.activate(idx)
                    self._list.see(idx)
            except Exception: pass
        return "break"

    def _up(self, _):
        if not self._popup.winfo_viewable(): return "break"
        try:
            cur = self._list.curselection()
            idx = (cur[0]-1) if cur else 0
            if idx >= 0:
                self._list.selection_clear(0, tk.END)
                self._list.selection_set(idx)
                self._list.activate(idx)
                self._list.see(idx)
        except Exception: pass
        return "break"
        
    def _enter(self, _):
        if self._popup.winfo_viewable():
            ch = self._cur()
            if ch is not None: self._choose(ch); return "break"
        if self._on_select: self._on_select(self.var.get()); return "break"
        
    def _click(self, _):
        ch = self._cur()
        if ch is not None: self._choose(ch)
        
    def _enter_list(self, _):
        ch = self._cur()
        if ch is not None: self._choose(ch); return "break"
        
    def _choose(self, text):
        self.var.set(text)
        self.icursor(tk.END)
        self.hide()
        if self._on_select: self._on_select(text)

class DatePicker(tk.Toplevel):
    RU = RU_MONTHS
    def __init__(self, master, initial: dt.date, on_pick: t.Callable[[str], None]):
        super().__init__(master)
        self.title("Выбор даты")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.cur = initial or dt.date.today()
        self.year = tk.IntVar(value=self.cur.year)
        self.month = tk.IntVar(value=self.cur.month)
        self.on_pick = on_pick
        
        head = ttk.Frame(self, padding=8)
        head.pack(fill=tk.X)
        ttk.Button(head, text="◀", width=3, command=self.prev).pack(side=tk.LEFT)
        self.lab = ttk.Label(head, text=self.title_text(), width=24, anchor="center")
        self.lab.pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(head, text="▶", width=3, command=self.next).pack(side=tk.LEFT)
        
        self.body = ttk.Frame(self, padding=(8,0,8,8))
        self.body.pack()
        
        ctl = ttk.Frame(self, padding=(8,0,8,8))
        ctl.pack(fill=tk.X)
        ttk.Button(ctl, text="Сегодня", command=self.pick_today).pack(side=tk.LEFT)
        ttk.Button(ctl, text="Закрыть", command=self.close).pack(side=tk.RIGHT)
        
        self.draw()
        self.center(master)

    def center(self, master):
        self.update_idletasks()
        x = master.winfo_rootx() + master.winfo_width()//2 - self.winfo_width()//2
        y = master.winfo_rooty() + master.winfo_height()//2 - self.winfo_height()//2
        self.geometry(f"+{x}+{y}")

    def title_text(self): 
        m = max(1, min(12, self.month.get()))
        return f"{self.RU[m-1]} {self.year.get()}"
        
    def prev(self): 
        m = self.month.get()
        self.month.set(12 if m==1 else m-1)
        self.year.set(self.year.get()-1 if m==1 else self.year.get())
        self.lab.config(text=self.title_text())
        self.draw()
        
    def next(self): 
        m = self.month.get()
        self.month.set(1 if m==12 else m+1)
        self.year.set(self.year.get()+1 if m==12 else self.year.get())
        self.lab.config(text=self.title_text())
        self.draw()

    def draw(self):
        for w in self.body.winfo_children(): w.destroy()
        days = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
        for i,d in enumerate(days): 
            ttk.Label(self.body, text=d, anchor="center", width=4).grid(row=0, column=i, padx=2, pady=2)
            
        cal = calendar.Calendar(firstweekday=0)
        row = 1
        for week in cal.monthdayscalendar(self.year.get(), self.month.get()):
            for col, day in enumerate(week):
                if day == 0: 
                    ttk.Label(self.body, text="").grid(row=row, column=col, padx=2, pady=2)
                else: 
                    ttk.Button(self.body, text=str(day), width=4, 
                               command=lambda d=day: self.choose(d)).grid(row=row, column=col, padx=1, pady=1)
            row += 1
            
    def choose(self, day):
        try:
            d = dt.date(self.year.get(), self.month.get(), day)
            self.on_pick(d.strftime(DATE_FMT))
        except Exception: pass
        self.close()
        
    def pick_today(self): 
        self.on_pick(dt.date.today().strftime(DATE_FMT))
        self.close()
        
    def close(self):
        try: self.grab_release()
        except Exception: pass
        self.destroy()