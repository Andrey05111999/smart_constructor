import os
import json
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import typing as t

from ..config import DRAFTS_DIR
from ..utils import unique_path, safe_filename, now_iso
from ..models import DraftIndex, DraftMeta
from ..pdf_renderer import PDFRenderer
from .base import BaseListWindow
from .widgets import SuggestEntry

class DraftsManager(BaseListWindow):
    COLS = [("name","Имя файла",320,"w"),
            ("category","Категория",160,"w"),
            ("store","Магазин",180,"w"),
            ("month","Месяц",80,"center"),
            ("listnum","№",60,"center"),
            ("updated","Обновлено",140,"center")]

    def __init__(self, app):
        super().__init__(app, "Черновики", size=(1200,720), minsize=(1100,680))
        top = ttk.Frame(self, padding=10); top.pack(fill=tk.X)
        ttk.Label(top, text="Поиск:").grid(row=0,column=0,sticky="w")
        self.q = tk.StringVar()
        self.search = SuggestEntry(top, values=[], textvariable=self.q, width=40, on_select=lambda _t: self.apply())
        self.search.grid(row=0,column=1,sticky="we",padx=(6,18))
        self.q.trace_add("write", lambda *_: self.apply())

        ttk.Label(top, text="Месяц:").grid(row=0,column=2,sticky="w")
        self.cb_month = ttk.Combobox(top, width=12, state="readonly", values=[])
        self.cb_month.grid(row=0,column=3,sticky="w",padx=(6,18)); self.cb_month.bind("<<ComboboxSelected>>", lambda _e: self.apply())

        ttk.Label(top, text="Категория:").grid(row=0,column=4,sticky="w")
        self.cb_cat = ttk.Combobox(top, width=20, state="readonly", values=[])
        self.cb_cat.grid(row=0,column=5,sticky="w",padx=(6,18)); self.cb_cat.bind("<<ComboboxSelected>>", lambda _e: self._on_cat())

        ttk.Label(top, text="Магазин:").grid(row=0,column=6,sticky="w")
        self.cb_store = ttk.Combobox(top, width=22, state="readonly", values=[])
        self.cb_store.grid(row=0,column=7,sticky="w",padx=(6,0)); self.cb_store.bind("<<ComboboxSelected>>", lambda _e: self.apply())
        top.grid_columnconfigure(1, weight=1)

        mid = ttk.Frame(self, padding=(10,0,10,10)); mid.pack(fill=tk.BOTH, expand=True)
        self.tree = self.build_tree(mid, self.COLS, selectmode="extended")

        self.tree.bind("<Double-1>", lambda _e: self.open_selected())
        self.tree.bind("<Return>", lambda _e: self.open_selected())
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())

        btns = ttk.Frame(self, padding=(10,0,10,12)); btns.pack(fill=tk.X)
        ttk.Button(btns, text="Открыть", style="Primary.TButton", command=self.open_selected).pack(side=tk.LEFT)
        ttk.Button(btns, text="Сохранить текущий как…", command=self.save_current_as).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(btns, text="Дублировать", command=self.duplicate_selected).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(btns, text="Переименовать", command=self.rename_selected).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(btns, text="Удалить", command=self.delete_selected).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(btns, text="Обновить", command=self.refresh).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)

        self.refresh()

    @property
    def idx(self) -> DraftIndex: return self.app.index

    def refresh(self):
        self.idx.scan()
        names = [r.name for r in self.idx.rows]; self.search.set_values(names)
        months = sorted(set([r.month for r in self.idx.rows if r.month])); self.cb_month["values"]=["Все"]+months; self.cb_month.set("Все")
        cats   = sorted(set([r.category for r in self.idx.rows if r.category])); self.cb_cat["values"]=["Все"]+cats; self.cb_cat.set("Все")
        self._update_store(); self.apply()

    def _update_store(self):
        cat = self.cb_cat.get()
        if cat and cat!="Все":
            stores = sorted(set([r.store for r in self.idx.rows if r.category==cat and r.store]))
        else:
            stores = sorted(set([r.store for r in self.idx.rows if r.store]))
        self.cb_store["values"] = ["Все"]+stores; self.cb_store.set("Все")

    def _on_cat(self): self._update_store(); self.apply()

    def apply(self):
        text = (self.q.get() or "").strip().lower()
        msel, csel, ssel = self.cb_month.get(), self.cb_cat.get(), self.cb_store.get()
        def ok(r: DraftMeta):
            if text and text not in r.search: return False
            if msel and msel!="Все" and r.month!=msel: return False
            if csel and csel!="Все" and r.category!=csel: return False
            if ssel and ssel!="Все" and r.store!=ssel: return False
            return True
        rows = [r for r in self.idx.rows if ok(r)]
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(rows):
            upd = (r.updated or "").replace("T"," ")
            self.tree.insert("", "end", iid=r.path, values=(r.name,r.category,r.store,r.month,r.listnum,upd), tags=("even",) if i%2==0 else ("odd",))
        self.title(f"Черновики — найдено: {len(rows)} / всего: {len(self.idx.rows)}")

    def _sel(self) -> str|None:
        sel = self.tree.selection()
        return sel[0] if sel else None
    def _sels(self) -> list[str]:
        return list(self.tree.selection())

    # actions
    def open_selected(self):
        p = self._sel()
        if not p: messagebox.showinfo("Открытие","Выберите черновик."); return
        if not os.path.exists(p):
            messagebox.showwarning("Открытие","Файл отсутствует. Обновляю список."); self.refresh(); return
        self.app.load_draft(p); self.destroy()

    def duplicate_selected(self):
        p = self._sel()
        if not p: messagebox.showinfo("Дублирование","Выберите черновик."); return
        if not os.path.exists(p):
            messagebox.showwarning("Дублирование","Файл отсутствует. Обновляю список."); self.refresh(); return
        base = os.path.basename(p)
        name = simpledialog.askstring("Дублировать","Имя нового черновика:", initialvalue=f"copy_{base}", parent=self)
        if not name: return
        name = safe_filename(name)
        if not name.lower().endswith(".json"): name += ".json"
        newp = os.path.join(DRAFTS_DIR, name)
        if os.path.exists(newp): messagebox.showinfo("Дубликат","Файл уже существует."); return
        try:
            with open(p,"r",encoding="utf-8") as f: data=json.load(f)
            data["timestamp"]=now_iso(); data["title"]=name
            with open(newp,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
            self.refresh(); messagebox.showinfo("Готово","Черновик продублирован.")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось продублировать:\n{e}")

    def rename_selected(self):
        p=self._sel()
        if not p: messagebox.showinfo("Переименование","Выберите черновик."); return
        if not os.path.exists(p):
            messagebox.showwarning("Переименование","Файл отсутствует. Обновляю список."); self.refresh(); return
        base=os.path.basename(p)
        newname=simpledialog.askstring("Переименовать","Новое имя файла:", initialvalue=base, parent=self)
        if not newname: return
        newname=safe_filename(newname)
        if not newname.lower().endswith(".json"): newname+=".json"
        newp=os.path.join(DRAFTS_DIR,newname)
        if newp==p: return
        if os.path.exists(newp): messagebox.showinfo("Дубликат","Такое имя уже есть."); return
        try:
            with open(p,"r",encoding="utf-8") as f: data=json.load(f)
            data["title"]=newname; data["timestamp"]=now_iso()
            with open(newp,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
            os.remove(p); self.refresh(); messagebox.showinfo("Готово","Переименовано.")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось переименовать:\n{e}")

    def delete_selected(self):
        sels = self._sels()
        if not sels:
            messagebox.showinfo("Удаление", "Выберите черновик(и).")
            return
        paths = [p for p in sels if os.path.exists(p)]
        missing = len(sels) - len(paths)
        if not paths:
            messagebox.showwarning("Удаление", "Выбранные файлы уже отсутствуют. Обновляю список.")
            self.refresh()
            return
        msg = f"Удалить {len(paths)} выбранных черновиков?"
        if missing: msg += f"\n(Ещё {missing} файл(ов) уже нет на диске.)"
        if not messagebox.askyesno("Подтверждение", msg): return
        errors = []
        for p in paths:
            try: os.remove(p)
            except Exception as e: errors.append((p, e))
        self.refresh()
        if errors:
            text = "Не удалось удалить:\n" + "\n".join(f"- {os.path.basename(p)}: {e}" for p, e in errors)
            messagebox.showerror("Ошибка", text)
        else:
            messagebox.showinfo("Готово", "Выбранные черновики удалены.")

    def save_current_as(self):
        default = self.app.default_draft_filename()
        path = filedialog.asksaveasfilename(title="Сохранить черновик", defaultextension=".json",
                                            initialfile=default, initialdir=DRAFTS_DIR,
                                            filetypes=[("Черновик JSON","*.json"),("Все файлы","*.*")])
        if not path: return
        try: self.app.save_draft(path); self.refresh()
        except Exception as e: messagebox.showerror("Ошибка", f"Не удалось сохранить:\n{e}")

class BatchPDFWindow(BaseListWindow):
    COLS = [("name","Файл",400,"w"),
            ("store","Магазин",220,"w"),
            ("month","Месяц",80,"center"),
            ("listnum","№",60,"center"),
            ("updated","Обновлено",160,"center")]
    def __init__(self, app):
        super().__init__(app, "Пакетный PDF", size=(1100,680), minsize=(960,620))
        top = ttk.Frame(self, padding=10); top.pack(fill=tk.X)
        ttk.Label(top,text="Категория:").grid(row=0,column=0,sticky="w")
        self.cb_cat = ttk.Combobox(top, state="readonly", width=28, values=[]); self.cb_cat.grid(row=0,column=1,sticky="w",padx=(6,18))
        self.cb_cat.bind("<<ComboboxSelected>>", lambda _e: (self._update_months(), self.apply()))
        ttk.Label(top,text="Месяц:").grid(row=0,column=2,sticky="w")
        self.cb_month = ttk.Combobox(top, state="readonly", width=14, values=[]); self.cb_month.grid(row=0,column=3,sticky="w",padx=(6,18))
        self.cb_month.bind("<<ComboboxSelected>>", lambda _e: self.apply())
        ttk.Label(top,text="Магазин:").grid(row=0,column=4,sticky="w")
        self.cb_store = ttk.Combobox(top, state="readonly", width=24, values=[]); self.cb_store.grid(row=0,column=5,sticky="w",padx=(6,0))
        self.cb_store.bind("<<ComboboxSelected>>", lambda _e: self.apply())
        top.grid_columnconfigure(6, weight=1)

        mid = ttk.Frame(self, padding=(10,0,10,10)); mid.pack(fill=tk.BOTH, expand=True)
        self.tree = self.build_tree(mid, self.COLS, selectmode="extended")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_sel_info())

        selbar = ttk.Frame(self, padding=(10,4,10,0)); selbar.pack(fill=tk.X)
        ttk.Button(selbar, text="Выбрать все", command=self.select_all).pack(side=tk.LEFT)
        ttk.Button(selbar, text="Снять выбор", command=self.clear_selection).pack(side=tk.LEFT, padx=(6,0))
        ttk.Button(selbar, text="Инвертировать", command=self.invert_selection).pack(side=tk.LEFT, padx=(6,0))
        self.sel_info = ttk.Label(selbar, text="Выбрано: 0"); self.sel_info.pack(side=tk.RIGHT)

        btns = ttk.Frame(self, padding=(10,8,10,12)); btns.pack(fill=tk.X)
        ttk.Button(btns, text="Построить PDF…", style="Primary.TButton", command=self.build_all).pack(side=tk.LEFT)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)

        self.rows: list[DraftMeta] = []; self.filtered: list[DraftMeta] = []
        self._fill_filters(); self.apply()

    @property
    def idx(self) -> DraftIndex: return self.app.index

    def _fill_filters(self):
        self.idx.scan()
        cats = sorted(set([r.category for r in self.idx.rows if r.category])); self.cb_cat["values"]=["Все"]+cats; self.cb_cat.set("Все")
        months = sorted(set([r.month for r in self.idx.rows if r.month])); self.cb_month["values"]=["Все"]+months; self.cb_month.set("Все")
        stores = sorted(set([r.store for r in self.idx.rows if r.store])); self.cb_store["values"]=["Все"]+stores; self.cb_store.set("Все")

    def _update_months(self):
        cat = self.cb_cat.get()
        if cat and cat!="Все":
            months = sorted(set([r.month for r in self.idx.rows if r.category==cat and r.month]))
            stores = sorted(set([r.store for r in self.idx.rows if r.category==cat and r.store]))
        else:
            months = sorted(set([r.month for r in self.idx.rows if r.month]))
            stores = sorted(set([r.store for r in self.idx.rows if r.store]))
        self.cb_month["values"]=["Все"]+months
        if self.cb_month.get() not in (["Все"]+months): self.cb_month.set("Все")
        self.cb_store["values"]=["Все"]+stores
        if self.cb_store.get() not in (["Все"]+stores): self.cb_store.set("Все")

    def apply(self):
        cat, mm, st = self.cb_cat.get(), self.cb_month.get(), self.cb_store.get()
        def ok(r: DraftMeta):
            if cat and cat!="Все" and r.category!=cat: return False
            if mm  and mm!="Все"  and r.month!=mm: return False
            if st  and st!="Все"  and r.store!=st: return False
            return True
        self.filtered = [r for r in self.idx.rows if ok(r)]
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.filtered):
            self.tree.insert("", "end", iid=r.path, values=(r.name,r.store,r.month,r.listnum,r.updated.replace("T"," ")),
                             tags=("even",) if i%2==0 else ("odd",))
        self._update_sel_info()

    def _update_sel_info(self):
        n = len(self.tree.selection())
        self.sel_info.config(text=f"Выбрано: {n} из {len(self.filtered)}")

    def select_all(self):
        try: self.tree.selection_set(self.tree.get_children())
        except Exception: pass
        self._update_sel_info()
    def clear_selection(self):
        try: self.tree.selection_remove(self.tree.get_children())
        except Exception: pass
        self._update_sel_info()
    def invert_selection(self):
        all_items = set(self.tree.get_children()); sel = set(self.tree.selection())
        self.tree.selection_set(tuple(all_items - sel)); self._update_sel_info()

    def build_all(self):
        sel = list(self.tree.selection())
        targets = [r for r in self.filtered if (not sel or r.path in sel)]
        if not targets:
            messagebox.showinfo("PDF","Нет файлов для выбранных фильтров."); return
        if not sel:
            if not messagebox.askyesno("PDF", f"Вы не выбрали файлы.\nПостроить PDF для всех {len(targets)} элементов?"):
                return
        folder = filedialog.askdirectory(title="Папка для сохранения PDF", initialdir=DRAFTS_DIR)
        if not folder: return

        for child in self.winfo_children():
            try: child.configure(state="disabled")
            except Exception: pass

        self._batch = {
            "targets": targets,
            "folder": folder,
            "i": 0, "ok": 0, "fail": 0, "cancel": False,
        }

        self._batch_dlg = tk.Toplevel(self)
        self._batch_dlg.title("Построение PDF…")
        self._batch_dlg.transient(self)
        self._batch_dlg.resizable(False, False)
        ttk.Label(self._batch_dlg, text="Идёт построение PDF…").pack(padx=12, pady=(12,4))
        self._batch_var = tk.IntVar(value=0)
        self._batch_prog = ttk.Progressbar(self._batch_dlg, maximum=len(targets), variable=self._batch_var, length=360, mode="determinate")
        self._batch_prog.pack(padx=12, pady=6)
        self._batch_lbl = ttk.Label(self._batch_dlg, text="0 / {}".format(len(targets)))
        self._batch_lbl.pack(padx=12, pady=(0,10))
        btns = ttk.Frame(self._batch_dlg); btns.pack(fill=tk.X, padx=12, pady=(0,12))
        ttk.Button(btns, text="Отмена", command=self._cancel_batch).pack(side=tk.RIGHT)

        self._batch_dlg.update_idletasks()
        x = self.winfo_rootx() + self.winfo_width()//2 - self._batch_dlg.winfo_width()//2
        y = self.winfo_rooty() + self.winfo_height()//2 - self._batch_dlg.winfo_height()//2
        self._batch_dlg.geometry(f"+{x}+{y}")
        try: self._batch_dlg.grab_set()
        except Exception: pass
        self.after(0, self._process_next_pdf)

    def _cancel_batch(self):
        if hasattr(self, "_batch"): self._batch["cancel"] = True

    def _process_next_pdf(self):
        b = getattr(self, "_batch", None)
        if not b: return
        if b["cancel"] or b["i"] >= len(b["targets"]):
            self._finish_batch()
            return
        r = b["targets"][b["i"]]
        try:
            with open(r.path, "r", encoding="utf-8") as f:
                state = json.load(f)
            base = os.path.splitext(safe_filename(os.path.basename(r.path)))[0] + ".pdf"
            out_path = unique_path(b["folder"], base)
            if self.app.pdf.build_pdf(state, output_path=out_path, open_after=False): b["ok"] += 1
            else: b["fail"] += 1
        except Exception: b["fail"] += 1
        b["i"] += 1
        try:
            self._batch_var.set(b["i"])
            self._batch_lbl.configure(text=f"{b['i']} / {len(b['targets'])}  |  Успешно: {b['ok']}  Ошибок: {b['fail']}")
            self.update_idletasks()
        except Exception: pass
        self.after(0, self._process_next_pdf)

    def _finish_batch(self):
        b = getattr(self, "_batch", None)
        try:
            if self._batch_dlg and self._batch_dlg.winfo_exists():
                try: self._batch_dlg.grab_release()
                except Exception: pass
                self._batch_dlg.destroy()
        except Exception: pass
        for child in self.winfo_children():
            try: child.configure(state="normal")
            except Exception: pass
        if not b: return
        if b["cancel"]:
            messagebox.showinfo("Отменено", f"Операция отменена.\nГотово: {b['i']} из {len(b['targets'])}\nУспешно: {b['ok']}\nОшибок: {b['fail']}")
        else:
            messagebox.showinfo("Готово", f"Файлов: {len(b['targets'])}\nУспешно: {b['ok']}\nОшибок: {b['fail']}\nПапка:\n{b['folder']}")
        PDFRenderer._open_external(b["folder"])
        self._batch = None