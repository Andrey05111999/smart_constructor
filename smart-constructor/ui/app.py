import os
import sys
import json
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkinter import font as tkfont
import datetime as dt

# Try to import TtkSpinbox, fall back to standard
try:
    from tkinter.ttk import Spinbox as TtkSpinbox
except ImportError:
    TtkSpinbox = tk.Spinbox

from ..config import (
    DATA_PATH, DRAFTS_DIR, AUTOSAVE_PATH, 
    RU_MONTHS, MONTHS_KV, ROWS, DATE_FMT,
    ITEMS_DEFAULT, MODES
)
from ..utils import (
    safe_filename, parse_int_relaxed, parse_float_relaxed, 
    now_iso, numbers_only
)
from ..models import CatalogManager, DraftIndex
from ..pdf_renderer import PDFRenderer

# UI Components
from .base import BaseWindow
from .widgets import AutoFilterCombobox, SuggestEntry, DatePicker
from .dialogs import askcombo_ru, ui_showinfo
from .drafts_window import DraftsManager, BatchPDFWindow
from .stats_window import StatsWindow

class ExistingStorePicker(BaseWindow):
    def __init__(self, app):
        self.app = app
        self.app.index.scan()
        super().__init__(app, "Существующий магазин", size=(820,440), minsize=(740,380))
        wrap = ttk.Frame(self, padding=12); wrap.pack(fill=tk.BOTH, expand=True)
        filt = ttk.LabelFrame(wrap, text="Выбор магазина"); filt.pack(fill=tk.X)

        ttk.Label(filt,text="Категория:").grid(row=0,column=0,sticky="w",padx=(10,6),pady=(10,6))
        self.cat = tk.StringVar(); cats = sorted(list(self.app.catalog.categories.keys()))
        self.cb_cat = ttk.Combobox(filt, state="readonly", values=cats, textvariable=self.cat, width=30)
        self.cb_cat.grid(row=0,column=1,sticky="w",pady=(10,6)); self.cb_cat.bind("<<ComboboxSelected>>", lambda _e: self._on_cat())

        ttk.Label(filt,text="Магазин:").grid(row=0,column=2,sticky="w",padx=(18,6),pady=(10,6))
        self.store = tk.StringVar()
        self.cb_store = ttk.Combobox(filt, state="normal", values=[], textvariable=self.store, width=34)
        self.cb_store.grid(row=0,column=3,sticky="w",pady=(10,6))
        for ev in ("<<ComboboxSelected>>","<FocusOut>","<Return>"):
            self.cb_store.bind(ev, lambda _e: self._update_preview())

        ttk.Label(filt,text="Глобальный поиск:").grid(row=1,column=0,sticky="w",padx=(10,6),pady=(0,10))
        self.q = tk.StringVar()
        self.search = SuggestEntry(filt, values=self._global_values(), textvariable=self.q, width=40, on_select=self._pick_global)
        self.search.grid(row=1,column=1,columnspan=3,sticky="we",pady=(0,10))
        for i in range(4): filt.grid_columnconfigure(i, weight=(1 if i in (1,3) else 0))

        prev = ttk.LabelFrame(wrap, text="Найденный черновик"); prev.pack(fill=tk.BOTH, expand=True, pady=(10,8))
        self.info = tk.Text(prev, height=7, wrap="word"); self.info.configure(state="disabled")
        self.info.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        btns = ttk.Frame(wrap); btns.pack(fill=tk.X)
        self.apply_btn = ttk.Button(btns, text="Заполнить из черновика…", style="Primary.TButton", command=self._apply, state="disabled")
        self.apply_btn.pack(side=tk.LEFT)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)

        if cats: self.cb_cat.set(cats[0]); self._on_cat()
        cur_cat = (self.app.cat_var.get() or "").strip()
        cur_st  = (self.app.store_var.get() or "").strip()
        if cur_cat and cur_cat in cats:
            self.cb_cat.set(cur_cat); self._on_cat()
            if cur_st and cur_st in self.cb_store["values"]: self.cb_store.set(cur_st)
        self._update_preview()

    def _global_values(self) -> list[str]:
        items=[]
        for cat, stores in self.app.catalog.categories.items():
            for st in stores: items.append(f"{st} — ({cat})")
        return sorted(items, key=str.lower)

    def _on_cat(self):
        cat = self.cat.get().strip()
        vals = sorted(self.app.catalog.categories.get(cat, [])) if cat in self.app.catalog.categories else []
        self.cb_store.configure(values=vals)
        self._update_preview()

    def _pick_global(self, text: str):
        if "— (" in text and text.endswith(")"):
            st = text.split("— (",1)[0].strip(); cat = text.split("— (",1)[1][:-1].strip()
            if cat in self.app.catalog.categories:
                self.cb_cat.set(cat); self._on_cat(); self.cb_store.set(st); self.store.set(st); self._update_preview()

    def _update_preview(self):
        cat, st = self.cat.get().strip(), self.store.get().strip()
        path, data = self.app.index.latest_for(cat, st)
        self._found_path, self._found_data = path, data
        self.info.configure(state="normal"); self.info.delete("1.0", tk.END)
        if not path or not data:
            self.info.insert(tk.END, "Черновик не найден для указанной пары Категория/Магазин.")
            self.apply_btn.configure(state="disabled")
        else:
            title = data.get("title") or os.path.basename(path)
            ts = data.get("timestamp") or ""
            if not ts:
                try: ts = dt.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
                except Exception: ts = ""
            mm = str(data.get("month") or "").zfill(2); ln = str(data.get("listnum") or "")
            disc = parse_float_relaxed(data.get("discount") or 0.0); vat = parse_float_relaxed(data.get("vat") or 0.0)
            mode = (data.get("mode") or "default")
            prices = data.get("prices") or {}
            lines = [
                f"Файл: {title}", f"Обновлён: {ts.replace('T',' ')}",
                f"Категория/Магазин: {cat} / {st}", f"Режим: {mode}",
                f"Скидка: {disc:.1f}%, НДС: {vat:.1f}%",
                f"Месяц/№ в том черновике: {mm} / {ln} (в текущем документе НЕ меняем)",
                "Цены по кодам:"
            ]
            for k in (data.get("codes") or []): lines.append(f"  {k}: {prices.get(k,'0')}")
            self.info.insert(tk.END, "\n".join(lines)); self.apply_btn.configure(state="normal")
        self.info.configure(state="disabled")

    def _apply(self):
        if not self._found_data: return
        if not messagebox.askyesno("Подтвердите",
            "Заполнить текущий документ настройками из найденного черновика?\n"
            "Будут обновлены: Режим/Коды, Цены, Скидка, НДС, Категория/Магазин.\n"
            "Месяц и № списка останутся как сейчас."):
            return
        self.app.autofill_from_state(self._found_data); self.destroy()

class PDFConstructorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Конструктор")
        self.geometry("1280x880"); self.minsize(1180,820)
        self._setup_style()

        self.catalog = CatalogManager(DATA_PATH)
        self.index   = DraftIndex(DRAFTS_DIR)
        self.pdf     = PDFRenderer(self)

        self.current_path = None
        self._recalc_job = None

        # Menus
        menubar = tk.Menu(self)
        filemenu = tk.Menu(menubar, tearoff=0)
        filemenu.add_command(label="Сохранить", accelerator="Ctrl+S", command=self.save_current)
        filemenu.add_command(label="Сохранить как…", accelerator="Ctrl+Shift+S", command=self.save_draft_dialog)
        filemenu.add_separator()
        filemenu.add_command(label="Открыть черновик…", accelerator="Ctrl+O", command=self.load_draft_dialog)
        filemenu.add_command(label="Черновики…", accelerator="Ctrl+D", command=self.open_drafts_manager)
        filemenu.add_separator()
        filemenu.add_command(label="Построить PDF (предпросмотр)", accelerator="Ctrl+P", command=self.build_pdf_preview)
        filemenu.add_command(label="Пакетный PDF…", command=self.open_batch_pdf)
        filemenu.add_separator()
        filemenu.add_command(label="Выход", command=self.on_close)
        menubar.add_cascade(label="Файл", menu=filemenu); self.config(menu=menubar)

        # Toolbar
        toolbar = ttk.Frame(self, padding=(10,4)); toolbar.pack(fill=tk.X)
        ttk.Button(toolbar, text="Новый", style="Primary.TButton", command=self.new_draft).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="Сохранить", command=self.save_current).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="Быстро сохранить", command=self.quick_save).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="Черновики…", command=self.open_drafts_manager).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="PDF (предпросмотр)", command=self.build_pdf_preview).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="Пакетный PDF…", command=self.open_batch_pdf).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="Существующий…", command=self.open_existing_store_picker).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(toolbar, text="Статистика…", command=self.open_stats).pack(side=tk.LEFT, padx=(8,0))
        self.status_var = tk.StringVar(value=""); ttk.Label(toolbar, textvariable=self.status_var).pack(side=tk.RIGHT)

        # Split pane
        self.pw = ttk.Panedwindow(self, orient="vertical"); self.pw.pack(fill=tk.BOTH, expand=True)

        # --- Settings Panel ---
        self.settings_root = ttk.Frame(self.pw)
        self.pw.add(self.settings_root, weight=1)

        top = ttk.Frame(self.settings_root, padding=10); top.pack(fill=tk.X)

        # 1. Store Card
        store_card = self._card(top); store_card.grid(row=0,column=0,sticky="nsew",padx=(0,10))
        ttk.Label(store_card, text="Магазин", style="Title.TLabel").grid(row=0,column=0,columnspan=4,sticky="w")
        ttk.Label(store_card, text="Категория:").grid(row=1,column=0,sticky="w",pady=(6,0))
        self.cat_var = tk.StringVar()
        self.cat_cb = AutoFilterCombobox(store_card, values=[], textvariable=self.cat_var, width=28, state="normal")
        self.cat_cb.grid(row=1,column=1,sticky="ew",pady=(6,0))
        self.cat_cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_store_cb())

        cbtns = ttk.Frame(store_card); cbtns.grid(row=1,column=2,columnspan=2,sticky="w",padx=(8,0))
        ttk.Button(cbtns, text="＋ Категория", command=self.add_category).pack(side=tk.LEFT)
        ttk.Button(cbtns, text="✎ Категорию", command=self.rename_selected_category).pack(side=tk.LEFT, padx=(6,0))
        ttk.Button(cbtns, text="🗑 Категорию", command=self.delete_selected_category).pack(side=tk.LEFT, padx=(6,0))

        ttk.Label(store_card, text="Магазин:").grid(row=2,column=0,sticky="w",pady=(6,0))
        self.store_var = tk.StringVar()
        self.store_cb = AutoFilterCombobox(store_card, values=[], textvariable=self.store_var, width=28, state="normal")
        self.store_cb.grid(row=2,column=1,sticky="ew",pady=(6,0))

        sbtns = ttk.Frame(store_card); sbtns.grid(row=2,column=2,columnspan=2,sticky="w",padx=(8,0))
        ttk.Button(sbtns, text="＋ Магазин", command=self.add_store).pack(side=tk.LEFT)
        ttk.Button(sbtns, text="✎ Магазин", command=self.rename_store).pack(side=tk.LEFT, padx=(6,0))
        ttk.Button(sbtns, text="⇄ Перенести", command=self.move_store).pack(side=tk.LEFT, padx=(6,0))
        ttk.Button(sbtns, text="🗑 Магазин", command=self.delete_store).pack(side=tk.LEFT, padx=(6,0))

        ttk.Label(store_card, text="Поиск магазина:").grid(row=3,column=0,sticky="w",pady=(6,0))
        self.search_store_var = tk.StringVar()
        self.search_store = SuggestEntry(
            store_card, values=self._global_store_values(), textvariable=self.search_store_var, width=28, on_select=self._on_search_pick
        )
        self.search_store.grid(row=3,column=1,sticky="ew",pady=(6,0))
        ttk.Button(store_card, text="Очистить", command=lambda: (self.search_store_var.set(""), self.search_store.set_values(self._global_store_values()), self.search_store.hide())).grid(row=3,column=2,sticky="w",padx=(8,0))
        ttk.Button(store_card, text="Черновики…", style="Primary.TButton", command=self.open_drafts_manager).grid(row=3,column=3,sticky="e")

        # 2. Mode Card
        mode_card = self._card(top); mode_card.grid(row=0,column=1,sticky="nsew",padx=(0,10))
        ttk.Label(mode_card, text="Режим", style="Title.TLabel").grid(row=0,column=0,sticky="w")
        self.mode_var = tk.StringVar(value="other")
        self.mode_rbs = []
        row = ttk.Frame(mode_card); row.grid(row=1,column=0,sticky="w",pady=(6,0))
        for key,label in (("default","Стандарт"),("tbilisi","Тбилиси"),("other","Другие (коды)"),("empty","Пустой")):
            rb = ttk.Radiobutton(row, text=label, variable=self.mode_var, value=key, command=self.rebuild_table)
            rb.pack(side=tk.LEFT, padx=(0,14))
            self.mode_rbs.append(rb)

        # 3. Period Card
        per_card = self._card(top); per_card.grid(row=0,column=2,sticky="nsew",padx=(0,10))
        ttk.Label(per_card, text="Период", style="Title.TLabel").grid(row=0,column=0,columnspan=2,sticky="w")
        ttk.Label(per_card, text="Месяц:").grid(row=1,column=0,sticky="w",pady=(6,0))
        self.month_var = tk.StringVar(value=dt.date.today().strftime("%m"))
        m = self.month_var.get()
        try: idx = max(1, min(12, int(m))) - 1; name = RU_MONTHS[idx]
        except Exception: name = RU_MONTHS[0]
        self.month_disp = tk.StringVar(value=f"{m} - {name}")
        self.month_cb = ttk.Combobox(per_card, state="readonly", width=18, values=[f"{m} - {name}" for m,name in MONTHS_KV], textvariable=self.month_disp)
        self.month_cb.grid(row=1,column=1,sticky="w",pady=(6,0))
        self.month_cb.bind("<<ComboboxSelected>>", lambda _e: self.month_var.set(self.month_cb.get().split(" - ")[0]))
        ttk.Label(per_card, text="Номер списка:").grid(row=2,column=0,sticky="w",pady=(6,0))
        self.listnum_var = tk.StringVar(value="1")
        TtkSpinbox(per_card, from_=1, to=9999, increment=1, width=8, textvariable=self.listnum_var).grid(row=2,column=1,sticky="w",pady=(6,0))

        # 4. Totals/Vat Card
        tot_card = self._card(top); tot_card.grid(row=0,column=3,sticky="nsew")
        ttk.Label(tot_card, text="Скидка и НДС", style="Title.TLabel").grid(row=0,column=0,columnspan=2,sticky="w")
        ttk.Label(tot_card, text="Скидка, %:").grid(row=1,column=0,sticky="w",pady=(6,0))
        self.discount_var = tk.StringVar(value="0.0")
        dspin = TtkSpinbox(tot_card, from_=0.0, to=100.0, increment=0.5, width=7, textvariable=self.discount_var, command=self.recalc_totals)
        dspin.grid(row=1,column=1,sticky="w",pady=(6,0))
        ttk.Label(tot_card, text="НДС, %:").grid(row=2,column=0,sticky="w",pady=(6,0))
        self.vat_var = tk.StringVar(value="18.0")
        vspin = TtkSpinbox(tot_card, from_=0.0, to=100.0, increment=0.5, width=7, textvariable=self.vat_var, command=self.recalc_totals)
        vspin.grid(row=2,column=1,sticky="w",pady=(6,0))
        for var in (self.discount_var, self.vat_var):
            var.trace_add("write", lambda *_: self._clamp_pct_and_recalc())
        dspin.bind("<FocusOut>", lambda e: self._clamp_pct_and_recalc())
        vspin.bind("<FocusOut>", lambda e: self._clamp_pct_and_recalc())

        for i in range(4): top.grid_columnconfigure(i, weight=1)

        # Prices
        prices_card = self._card(self.settings_root, pad=10); prices_card.pack(fill=tk.X, padx=10, pady=(6,0))
        ttk.Label(prices_card, text="Цены за единицу (по кодам)", style="Title.TLabel").pack(anchor="w")
        self.codes_row = ttk.Frame(prices_card)
        self.prices_row = ttk.Frame(prices_card); self.prices_row.pack(anchor="w",pady=(6,0))
        self.code_edit_vars = [tk.StringVar(value=ITEMS_DEFAULT[i]) for i in range(4)]
        self.price_vars = {}

        # --- Table Panel ---
        self.table_root = ttk.Frame(self.pw)
        self.pw.add(self.table_root, weight=3)
        try:
            self.pw.paneconfigure(self.settings_root, weight=1, minsize=260)
            self.pw.paneconfigure(self.table_root,    weight=3, minsize=240)
        except Exception: pass

        table_card = self._card(self.table_root, pad=10); table_card.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        head_row = ttk.Frame(table_card); head_row.pack(fill=tk.X)
        ttk.Label(head_row, text="Таблица (35 строк)", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(head_row, text="* Двойной клик по дате — календарь").pack(side=tk.RIGHT)
        self.table_container = ttk.Frame(table_card); self.table_container.pack(fill=tk.BOTH, expand=True, pady=(6,0))
        self.totals_lbl = ttk.Label(self.table_root, text="", anchor="e"); self.totals_lbl.pack(fill=tk.X, padx=12, pady=(0,8))

        # State Init
        self.vars = {}
        self.item_codes = []
        self._refresh_category_cb()
        self._apply_current_mode_codes(); self._build_codes_row(); self._build_prices_row(); self._build_table()
        
        # Binds
        self.bind_all("<Control-s>", lambda e: self.save_current())
        self.bind_all("<Control-S>", lambda e: self.save_draft_dialog())
        self.bind_all("<Control-o>", lambda e: self.load_draft_dialog())
        self.bind_all("<Control-d>", lambda e: self.open_drafts_manager())
        self.bind_all("<Control-p>", lambda e: self.build_pdf_preview())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._set_window_title()
        self._set_mode_locked(False)
        self.after_idle(self._set_default_sash)

    # --- Methods ---
    def _setup_style(self):
        style = ttk.Style(self)
        try: style.theme_use("clam")
        except Exception: pass
        base = tkfont.nametofont("TkDefaultFont")
        if sys.platform.startswith("win"): family = "Segoe UI"
        elif sys.platform == "darwin": family = "SF Pro Text"
        else: family = "DejaVu Sans"
        try:
            base.configure(family=family, size=max(11, int(base.actual("size"))))
            tkfont.nametofont("TkTextFont").configure(family=family, size=base.actual("size"))
            tkfont.nametofont("TkMenuFont").configure(family=family, size=base.actual("size"))
        except Exception: pass
        style.configure("Card.TFrame", background="#FFFFFF", relief="groove", borderwidth=1)
        style.configure("Title.TLabel", font=(base.actual("family"), max(11, int(base.actual("size"))), "bold"))
        style.configure("Primary.TButton", padding=6)
        style.configure("Tall.Treeview", rowheight=30)
        style.configure("Tall.Treeview.Heading", padding=(8, 6))
        style.configure("Buy.TEntry", fieldbackground="#B7F5C9")
        style.configure("Ret.TEntry", fieldbackground="#FFC2C2")

    def _card(self, master, pad=8):
        f = ttk.Frame(master, style="Card.TFrame", padding=pad)
        for i in range(5): f.grid_columnconfigure(i, weight=1)
        return f

    def status(self, text: str, ttl_ms: int = 3500):
        try:
            self.status_var.set(text)
            if ttl_ms: self.after(ttl_ms, lambda: self.status_var.set(""))
        except Exception: pass

    def _set_window_title(self):
        base = os.path.basename(self.current_path) if self.current_path else "без имени"
        self.title(f"Конструктор — {base}")

    def _set_mode_locked(self, locked: bool):
        self.mode_locked = bool(locked)
        for rb in getattr(self, "mode_rbs", []):
            try: rb.configure(state=("disabled" if locked else "normal"))
            except Exception: pass

    def _set_default_sash(self, tries=10, last_h=-1):
        try:
            self.update_idletasks()
            h = self.pw.winfo_height()
            if h <= 1 or h != last_h:
                if tries > 0: self.after(80, lambda: self._set_default_sash(tries-1, h))
                return
            pos = max(260, int(h * 0.42))
            try: self.pw.sashpos(0, pos)
            except Exception: pass
        except Exception: pass

    # Catalog
    def _refresh_category_cb(self, prefer=None):
        values = sorted(list(self.catalog.categories.keys()))
        self.cat_cb.set_values(values)
        target = None
        if values:
            if prefer and prefer in self.catalog.categories: target=prefer
            elif self.cat_var.get() in self.catalog.categories: target=self.cat_var.get()
            else: target = values[0]
        self.cat_var.set(target or ""); self.cat_cb.set(target or "")
        self._refresh_store_cb()

    def _refresh_store_cb(self):
        cat = self.cat_var.get()
        stores = self.catalog.categories.get(cat, []) if cat in self.catalog.categories else []
        self.store_cb.set_values(stores)
        cur = (self.store_var.get() or "").strip()
        if stores:
            self.store_cb.set(cur if cur in stores else stores[0]); self.store_var.set(self.store_cb.get())
        else:
            self.store_cb.set(""); self.store_var.set("")

    def _global_store_values(self):
        items=[]
        for cat, stores in self.catalog.categories.items():
            for st in stores: items.append(f"{st} — ({cat})")
        return sorted(items, key=str.lower)

    def _on_search_pick(self, text: str):
        if "— (" in text and text.endswith(")"):
            st = text.split("— (",1)[0].strip(); cat = text.split("— (",1)[1][:-1].strip()
            if cat in self.catalog.categories:
                self.cat_var.set(cat); self.cat_cb.set(cat); self._refresh_store_cb(); self.store_cb.set(st); self.store_var.set(st)
        self.search_store_var.set(""); self.search_store.hide()

    def add_category(self):
        name = simpledialog.askstring("Новая категория", "Название категории:", parent=self)
        if not name or not name.strip(): return
        if not self.catalog.add_category(name.strip()):
            messagebox.showinfo("Категория", "Такая категория уже существует.")
            return
        self._refresh_category_cb(prefer=name.strip())
        self.search_store.set_values(self._global_store_values())

    def rename_selected_category(self):
        old = (self.cat_var.get() or "").strip()
        if not old: return
        new = simpledialog.askstring("Переименовать", "Новое название:", initialvalue=old, parent=self)
        if not new or not new.strip(): return
        if not self.catalog.rename_category(old, new.strip()):
            messagebox.showinfo("Ошибка", "Не удалось переименовать.")
            return
        self._refresh_category_cb(prefer=new.strip())
        self.search_store.set_values(self._global_store_values())

    def delete_selected_category(self):
        cat = (self.cat_var.get() or "").strip()
        if not cat: return
        if not messagebox.askyesno("Удалить", f"Удалить категорию «{cat}»?"): return
        if not self.catalog.delete_category(cat): messagebox.showinfo("Ошибка", "Не удалось удалить.")
        else:
            self._refresh_category_cb(prefer=None)
            self.store_cb.set(""); self.store_var.set("")
            self.search_store.set_values(self._global_store_values())

    def add_store(self):
        cat = (self.cat_var.get() or "").strip()
        if not cat: return
        name = simpledialog.askstring("Новый магазин", f"Название (в «{cat}»):", parent=self)
        if not name or not name.strip(): return
        if not self.catalog.add_store(cat, name.strip()):
            messagebox.showinfo("Ошибка", "Такой магазин уже есть.")
            return
        self._refresh_store_cb()
        self.store_cb.set(name.strip()); self.store_var.set(name.strip())
        self.search_store.set_values(self._global_store_values())

    def rename_store(self):
        cat = (self.cat_var.get() or "").strip(); st = (self.store_var.get() or "").strip()
        if not cat or not st: return
        new = simpledialog.askstring("Переименовать", "Новое название:", initialvalue=st, parent=self)
        if not new or not new.strip(): return
        if not self.catalog.rename_store(cat, st, new.strip()):
            messagebox.showinfo("Ошибка", "Не удалось переименовать.")
            return
        self._refresh_store_cb()
        self.store_cb.set(new.strip()); self.store_var.set(new.strip())
        self.search_store.set_values(self._global_store_values())

    def move_store(self):
        cat_from = (self.cat_var.get() or "").strip(); st = (self.store_var.get() or "").strip()
        if not cat_from or not st: return
        cats = sorted(self.catalog.categories.keys())
        if cat_from in cats: cats.remove(cat_from)
        if not cats: return
        dst = askcombo_ru("Перенос", f"Перенести «{st}» в:", cats, initial=cats[0], parent=self)
        if not dst or dst==cat_from: return
        if not self.catalog.move_store(cat_from, st, dst):
            messagebox.showinfo("Ошибка", "Не удалось перенести.")
            return
        self._refresh_category_cb(prefer=dst)
        self.store_cb.set(st); self.store_var.set(st)
        self.search_store.set_values(self._global_store_values())

    def delete_store(self):
        cat = (self.cat_var.get() or "").strip(); st = (self.store_var.get() or "").strip()
        if not cat or not st: return
        if not messagebox.askyesno("Удалить", f"Удалить магазин «{st}»?"): return
        if not self.catalog.delete_store(cat, st): messagebox.showinfo("Ошибка", "Не удалось удалить.")
        else:
            self._refresh_store_cb()
            self.store_cb.set(""); self.store_var.set("")
            self.search_store.set_values(self._global_store_values())

    # Codes/Table
    def _build_codes_row(self):
        for w in self.codes_row.winfo_children(): w.destroy()
        mode = (self.mode_var.get() or "").strip().lower()
        if mode not in ("other", "empty"):
            if self.codes_row.winfo_ismapped(): self.codes_row.pack_forget()
            return
        if not self.codes_row.winfo_ismapped(): self.codes_row.pack(anchor="w", pady=(6, 0))
        ttk.Label(self.codes_row, text="Коды:", style="Title.TLabel").pack(side=tk.LEFT, padx=(0,8))
        for var in self.code_edit_vars:
            e = ttk.Entry(self.codes_row, textvariable=var, width=8, justify="center")
            e.pack(side=tk.LEFT, padx=(0,8))
            e.bind("<Return>", lambda _e: self.apply_custom_codes())
            e.bind("<FocusOut>", lambda _e: self.apply_custom_codes())
        ttk.Button(self.codes_row, text="Применить коды", command=self.apply_custom_codes).pack(side=tk.LEFT, padx=(6,0))
        ttk.Label(self.codes_row, text="(режим «Другие/Пустой» — редактируемые коды)").pack(side=tk.LEFT, padx=(8,0))

    def _apply_current_mode_codes(self):
        mode = self.mode_var.get()
        if mode in ("other","empty"):
            edits = [v.get().strip() for v in self.code_edit_vars if v.get().strip()]
            self.item_codes = (edits or ITEMS_DEFAULT)[:4]
        else:
            self.item_codes = MODES.get(mode, ITEMS_DEFAULT)[:]

    def apply_custom_codes(self):
        old_price_map = {code: (self.price_vars.get(code, tk.StringVar(value="0")).get()) for code in self.item_codes}
        old_prices_by_slot = [old_price_map.get(code, "0") for code in self.item_codes]
        self._apply_current_mode_codes()
        self._build_prices_row()
        for i, code in enumerate(self.item_codes):
            if code in old_price_map: self.price_vars[code].set(old_price_map[code])
            elif i < len(old_prices_by_slot): self.price_vars[code].set(old_prices_by_slot[i])
        self._build_table()
        self.recalc_totals()

    def _build_prices_row(self):
        for w in self.prices_row.winfo_children(): w.destroy()
        old = {k:v.get() for k,v in self.price_vars.items()}
        self.price_vars.clear()
        for code in self.item_codes:
            wrap = ttk.Frame(self.prices_row); wrap.pack(side=tk.LEFT, padx=(0,16))
            ttk.Label(wrap, text=code, style="Title.TLabel").pack(side=tk.TOP, anchor="w")
            v = tk.StringVar(value=old.get(code,"0")); self.price_vars[code]=v
            e = ttk.Entry(wrap, textvariable=v, width=8, justify="center"); e.pack(side=tk.TOP)
            v.trace_add("write", lambda *_: self.request_recalc_totals())
            e.bind("<FocusOut>", lambda _e: self.recalc_totals())

    def _bind_mousewheel(self, canvas, also=None):
        widgets = [canvas] + (also or [])
        def on_wheel(e):
            delta = e.delta
            if sys.platform=="darwin": step = -1 if delta>0 else 1
            else:
                try: step = int(-delta/120) if delta else 0
                except: step = 0
                if step==0: step = -1 if delta>0 else 1
            canvas.yview_scroll(step,"units"); return "break"
        def on_up(_): canvas.yview_scroll(-1,"units"); return "break"
        def on_down(_): canvas.yview_scroll(1,"units"); return "break"
        def bind_all(_=None):
            try:
                if sys.platform.startswith("win") or sys.platform=="darwin": self.bind_all("<MouseWheel>", on_wheel, add="+")
                else: self.bind_all("<Button-4>", on_up, add="+"); self.bind_all("<Button-5>", on_down, add="+")
            except: pass
        def unbind_all(_=None):
            try:
                if sys.platform.startswith("win") or sys.platform=="darwin": self.unbind_all("<MouseWheel>")
                else: self.unbind_all("<Button-4>"); self.unbind_all("<Button-5>")
            except: pass
        for w in widgets:
            try: w.unbind("<Enter>"); w.unbind("<Leave>"); w.unbind("<Destroy>")
            except: pass
            w.bind("<Enter>", bind_all, add="+"); w.bind("<Leave>", unbind_all, add="+"); w.bind("<Destroy>", unbind_all, add="+")

    def _build_table(self):
        try: self.table_container.unbind("<Configure>")
        except: pass
        for w in self.table_container.winfo_children(): w.destroy()

        canvas = tk.Canvas(self.table_container, highlightthickness=0, bg="#FFFFFF")
        vscroll = ttk.Scrollbar(self.table_container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vscroll.set)
        header = ttk.Frame(self.table_container); header.pack(side=tk.TOP, fill=tk.X)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True); vscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._bind_mousewheel(canvas, also=[header])

        inner = ttk.Frame(canvas, padding=(4,6))
        inner_id = canvas.create_window((0,0), window=inner, anchor="nw")
        def on_cfg(_=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfig(inner_id, width=canvas.winfo_width())
        inner.bind("<Configure>", on_cfg); canvas.bind("<Configure>", on_cfg)

        ttk.Label(header, text="Дата", style="Title.TLabel", anchor="center").grid(row=0,column=0,rowspan=2,sticky="nsew",padx=3,pady=3)
        ttk.Label(header, text="Номер", style="Title.TLabel", anchor="center").grid(row=0,column=1,rowspan=2,sticky="nsew",padx=3,pady=3)
        c=2
        for code in self.item_codes:
            ttk.Label(header, text=code, style="Title.TLabel", anchor="center").grid(row=0,column=c,columnspan=2,sticky="nsew",padx=3,pady=(3,0))
            ttk.Label(header, text="П-ка", anchor="center").grid(row=1,column=c,sticky="nsew",padx=3,pady=(0,3))
            ttk.Label(header, text="В-ат", anchor="center").grid(row=1,column=c+1,sticky="nsew",padx=3,pady=(0,3))
            c+=2
        spacer_col = c
        header.grid_columnconfigure(0, weight=0, minsize=120, uniform="cols")
        header.grid_columnconfigure(1, weight=0, minsize=90, uniform="cols")
        for i in range(2, spacer_col): header.grid_columnconfigure(i, weight=1, minsize=92, uniform="cols")
        header.grid_columnconfigure(spacer_col, weight=0, minsize=vscroll.winfo_width() or 16)

        for i in range(spacer_col):
            if i==0: inner.grid_columnconfigure(i, weight=0, minsize=120, uniform="cols")
            elif i==1: inner.grid_columnconfigure(i, weight=0, minsize=90, uniform="cols")
            else: inner.grid_columnconfigure(i, weight=1, minsize=92, uniform="cols")

        self.vars.clear()
        default_month = int(self.month_var.get() or dt.date.today().strftime("%m"))
        default_year  = dt.date.today().year

        for r in range(ROWS):
            dv = tk.StringVar(); self.vars[(r,"date")] = dv
            de = ttk.Entry(inner, textvariable=dv, width=14, justify="center")
            de.grid(row=r,column=0,sticky="nsew",padx=2,pady=3,ipady=2)
            def opener(var):
                def _(_=None):
                    try: cur = dt.datetime.strptime(var.get(), DATE_FMT).date()
                    except: cur = dt.date(default_year, default_month, 1)
                    DatePicker(self, initial=cur, on_pick=lambda s: var.set(s))
                return _
            de.bind("<Double-Button-1>", opener(dv)); de.bind("<F4>", opener(dv))

            nv = tk.StringVar(); self.vars[(r,"num")] = nv
            ttk.Entry(inner, textvariable=nv, width=10, justify="center").grid(row=r,column=1,sticky="nsew",padx=2,pady=3,ipady=2)
            c=2
            for code in self.item_codes:
                bv, rv = tk.StringVar(value=""), tk.StringVar(value="")
                self.vars[(r,f"{code}_buy")] = bv; self.vars[(r,f"{code}_ret")] = rv
                ttk.Entry(inner, textvariable=bv, width=8, justify="center", style="Buy.TEntry").grid(row=r, column=c, sticky="nsew", padx=2, pady=3, ipady=2)
                ttk.Entry(inner, textvariable=rv, width=8, justify="center", style="Ret.TEntry").grid(row=r, column=c+1, sticky="nsew", padx=2, pady=3, ipady=2)
                c+=2
                for sv in (bv,rv): sv.trace_add("write", lambda *_: self.request_recalc_totals())
        
        self.recalc_totals()
        def sync_spacer(_=None):
            try: header.grid_columnconfigure(spacer_col, minsize=vscroll.winfo_width() or 16)
            except: pass
        self.table_container.bind("<Configure>", sync_spacer)

    def _get_pct(self, var):
        try: v = parse_float_relaxed(var.get())
        except: return 0.0
        return max(0.0, min(100.0, v))

    def _clamp_pct_and_recalc(self):
        for var in (self.discount_var, self.vat_var):
            try:
                v = parse_float_relaxed(var.get())
                if var.get().strip()!="": var.set(f"{max(0.0, min(100.0, v)):.1f}")
            except: pass
        self.request_recalc_totals()

    def request_recalc_totals(self):
        if self._recalc_job: self.after_cancel(self._recalc_job)
        self._recalc_job = self.after(120, self.recalc_totals)

    def collect_totals(self):
        totals={}
        for code in self.item_codes:
            qty=0
            for r in range(ROWS):
                b = parse_int_relaxed(self.vars.get((r,f"{code}_buy"), tk.StringVar()).get())
                rt= parse_int_relaxed(self.vars.get((r,f"{code}_ret"), tk.StringVar()).get())
                qty += b - rt
            price = parse_float_relaxed(self.price_vars.get(code, tk.StringVar(value="0")).get())
            totals[code] = {"qty": qty, "price": price, "value": qty*price}
        subtotal = sum(t["value"] for t in totals.values())
        disc = self._get_pct(self.discount_var)
        after = subtotal * (1 - disc/100.0)
        vat  = self._get_pct(self.vat_var)
        total = after * (1 + vat/100.0)
        return totals, subtotal, after, total, disc, vat

    def recalc_totals(self):
        self._recalc_job=None
        totals, subtotal, after, total, disc, vat = self.collect_totals()
        disc_amt = subtotal * (disc/100.0)
        parts = [f"{code}: кол-во={t['qty']} цена={t['price']:.2f} сумма={t['value']:.2f}" for code,t in totals.items()]
        parts += [f"Итого (до): {subtotal:.2f}", f"Скидка: -{disc_amt:.2f}", f"После: {after:.2f}", f"С НДС: {total:.2f}"]
        self.totals_lbl.configure(text="  |  ".join(parts))

    def rebuild_table(self):
        self._apply_current_mode_codes()
        prev = {k: v.get() for k, v in self.price_vars.items()}
        self._build_codes_row(); self._build_prices_row()
        for c,v in prev.items():
            if c in self.price_vars: self.price_vars[c].set(v)
        self._build_table()

    def serialize_state(self) -> dict:
        state = {
            "version": 1, "timestamp": now_iso(), "title": "",
            "category": (self.cat_var.get() or "").strip(),
            "store": (self.store_var.get() or "").strip(),
            "mode": self.mode_var.get(),
            "month": self.month_var.get(),
            "listnum": (self.listnum_var.get() or "").strip(),
            "discount": self._get_pct(self.discount_var),
            "vat": self._get_pct(self.vat_var),
            "codes": list(self.item_codes),
            "code_edits": [v.get().strip() for v in self.code_edit_vars],
            "prices": {c: (self.price_vars.get(c, tk.StringVar(value="0")).get() or "0") for c in self.item_codes},
            "rows": []
        }
        for r in range(ROWS):
            row = {"date": self.vars[(r,"date")].get(), "num": self.vars[(r,"num")].get(), "items": {}}
            for code in self.item_codes:
                row["items"][code] = {"buy": self.vars[(r,f"{code}_buy")].get(), "ret": self.vars[(r,f"{code}_ret")].get()}
            state["rows"].append(row)
        return state

    def apply_state(self, state: dict):
        mode = (state.get("mode") or "default").strip().lower()
        self.mode_var.set(mode)
        edits = state.get("code_edits") or []; saved = state.get("codes") or []
        if saved: self.item_codes = ([str(c).strip() for c in saved if str(c).strip()] + ITEMS_DEFAULT)[:4]
        elif mode in ("other","empty"): self.item_codes = ([str(v).strip() for v in edits if str(v).strip()] or ITEMS_DEFAULT)[:4]
        else: self.item_codes = MODES.get(mode, ITEMS_DEFAULT)[:]
        
        if mode in ("other","empty") and edits:
            for i,v in enumerate(self.code_edit_vars):
                if i<len(edits): v.set(edits[i])
        
        self._build_codes_row(); self._build_prices_row(); self._build_table()
        
        mm = str(state.get("month") or "").zfill(2)
        if mm in [m for m,_ in MONTHS_KV]:
            self.month_var.set(mm); self.month_cb.set(f"{mm} - {RU_MONTHS[int(mm)-1]}")
        self.listnum_var.set(state.get("listnum") or "1")
        self.discount_var.set(f"{float(state.get('discount') or 0.0):.1f}")
        self.vat_var.set(f"{float(state.get('vat') or 0.0):.1f}")
        
        for c in self.item_codes:
            pv = str((state.get("prices") or {}).get(c, "0"))
            if c in self.price_vars: self.price_vars[c].set(pv)
        
        rows = state.get("rows") or []
        for r, row in enumerate(rows[:ROWS]):
            self.vars[(r,"date")].set(row.get("date","")); self.vars[(r,"num")].set(row.get("num",""))
            items = row.get("items") or {}
            for c in self.item_codes:
                self.vars[(r,f"{c}_buy")].set(items.get(c, {}).get("buy",""))
                self.vars[(r,f"{c}_ret")].set(items.get(c, {}).get("ret",""))
        
        cat = (state.get("category") or "").strip(); st = (state.get("store") or "").strip()
        if cat: self.catalog.ensure(cat, st)
        self._refresh_category_cb(prefer=cat)
        if cat in self.catalog.categories and st in self.catalog.categories[cat]:
            self.store_cb.set(st); self.store_var.set(st)
        self.recalc_totals()

    def autofill_from_state(self, src: dict):
        keep_dn = []
        for r in range(ROWS):
            keep_dn.append((self.vars[(r, "date")].get(), self.vars[(r, "num")].get()))
        
        cat = (src.get("category") or "").strip(); st = (src.get("store") or "").strip()
        if cat: self.catalog.ensure(cat, st)
        self._refresh_category_cb(prefer=cat)
        if st and cat in self.catalog.categories: self.store_cb.set(st); self.store_var.set(st)
        
        mode = (src.get("mode") or "default").strip().lower()
        saved = [str(c).strip() for c in (src.get("codes") or []) if str(c).strip()]
        edits = [str(c).strip() for c in (src.get("code_edits") or []) if str(c).strip()]
        
        if saved: new_codes = saved[:4]
        elif mode in ("other", "empty"): new_codes = (edits or ITEMS_DEFAULT)[:4]
        else: new_codes = MODES.get(mode, ITEMS_DEFAULT)[:]
        
        src_prices = (src.get("prices") or {})
        old_pmap = {code: self.price_vars.get(code, tk.StringVar(value="0")).get() for code in self.item_codes}
        old_p_list = [old_pmap.get(code,"0") for code in self.item_codes]
        
        self.mode_var.set(mode)
        self.item_codes = list(new_codes)
        if mode in ("other", "empty"):
            for i, var in enumerate(self.code_edit_vars):
                var.set(new_codes[i] if i < len(new_codes) else "")
        
        self._build_codes_row(); self._build_prices_row()
        
        for i, code in enumerate(self.item_codes):
            val = "0"
            if code in src_prices: val = str(src_prices[code])
            elif code in old_pmap: val = old_pmap[code]
            elif i < len(old_p_list): val = old_p_list[i]
            self.price_vars[code].set(val)
            
        self.discount_var.set(f"{float(src.get('discount') or 0.0):.1f}")
        self.vat_var.set(f"{float(src.get('vat') or 0.0):.1f}")
        
        self._build_table()
        for r, (d, n) in enumerate(keep_dn[:ROWS]):
            self.vars[(r, "date")].set(d); self.vars[(r, "num")].set(n)
        
        self.recalc_totals(); self.status("Параметры заполнены из черновика")

    def _draft_key(self, state):
        return ((state.get("category") or "").strip().casefold(),
                (state.get("store") or "").strip().casefold(),
                str(state.get("month") or "").zfill(2),
                str(state.get("listnum") or "").strip())

    def _find_duplicate_path(self, state):
        self.index.scan()
        return self.index.find_by_key(state.get("category") or "", state.get("store") or "",
                                      state.get("month") or "", state.get("listnum") or "")

    def default_draft_filename(self):
        cat = (self.cat_var.get() or "").strip() or "Каталог"
        st  = (self.store_var.get() or "").strip() or "Магазин"
        mm  = (self.month_var.get() or "").zfill(2) or "MM"
        ln  = (self.listnum_var.get() or "1")
        return safe_filename(f"{cat}__{st}__{mm}_{ln}.json")

    def save_draft(self, path):
        data = self.serialize_state(); data["title"]=os.path.basename(path)
        dup_path = self._find_duplicate_path(data)
        if dup_path and os.path.abspath(dup_path)!=os.path.abspath(path):
            if not messagebox.askyesno("Дубликат", f"Черновик с такими реквизитами уже есть:\n{os.path.basename(dup_path)}\nПерезаписать?"): return
            path = dup_path; data["title"]=os.path.basename(path)
        try:
            with open(path,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
            self.current_path=path; self._set_window_title()
            messagebox.showinfo("Сохранено", os.path.basename(path))
        except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _maybe_redirect_save_path(self):
        if not self.current_path: return None
        sugg = os.path.basename(self.default_draft_filename() or "")
        curr = os.path.basename(self.current_path)
        same = (os.path.normcase(sugg) == os.path.normcase(curr)) if os.name == "nt" else (sugg == curr)
        if same: return self.current_path
        res = messagebox.askyesnocancel("Имя файла", f"Имя файла не совпадает с полями.\nТекущее: {curr}\nНовое: {sugg}\nСохранить как новый?")
        if res is None: return None
        if res is False: return self.current_path
        return os.path.join(os.path.dirname(self.current_path), sugg)

    def save_current(self):
        target = self._maybe_redirect_save_path()
        if self.current_path and target is None: return
        if target: self.save_draft(target); return
        self.save_draft_dialog()

    def quick_save(self):
        try:
            data = self.serialize_state(); dup = self._find_duplicate_path(data)
            if dup:
                if messagebox.askyesno("Быстрое сохранение", f"Перезаписать {os.path.basename(dup)}?"):
                    self.save_draft(dup); return
                return
            base = self.default_draft_filename(); path = os.path.join(DRAFTS_DIR, base)
            if os.path.exists(path):
                ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
                root, ext = os.path.splitext(base); path = os.path.join(DRAFTS_DIR, f"{root}_{ts}{ext}")
            self.save_draft(path)
        except Exception as e: messagebox.showerror("Ошибка", str(e))

    def new_draft(self):
        if not messagebox.askyesno("Новый", "Очистить форму?"): return
        bc = MODES["default"]
        state = {
            "mode":"other","month":dt.date.today().strftime("%m"),"listnum":"1","discount":0.0,"vat":18.0,
            "codes":[],"code_edits":list(bc),"prices":{c:"0" for c in bc},
            "rows":[{"date":"", "num":"", "items":{c:{"buy":"", "ret":""} for c in bc}} for _ in range(ROWS)],
            "category":"","store":""
        }
        self.apply_state(state)
        self.cat_cb.set(""); self.cat_var.set(""); self.store_cb.set(""); self.store_var.set("")
        self.search_store_var.set(""); self.search_store.hide()
        self.current_path=None; self._set_window_title(); self._set_mode_locked(False)

    def load_draft(self, path, silent=False):
        try:
            with open(path,"r",encoding="utf-8") as f: data=json.load(f)
            self.apply_state(data)
            self._set_mode_locked(True)
            self.current_path = None if os.path.abspath(path)==os.path.abspath(AUTOSAVE_PATH) else path
            self._set_window_title(); self.search_store_var.set(""); self.search_store.hide()
            if not silent: messagebox.showinfo("Загружено", os.path.basename(path))
        except Exception as e: messagebox.showerror("Ошибка", str(e))

    def save_draft_dialog(self):
        path = filedialog.asksaveasfilename(title="Сохранить", defaultextension=".json", initialdir=DRAFTS_DIR,
                                            initialfile=self.default_draft_filename(), filetypes=[("JSON","*.json")])
        if path: self.save_draft(path)

    def load_draft_dialog(self):
        path = filedialog.askopenfilename(title="Открыть", initialdir=DRAFTS_DIR, filetypes=[("JSON","*.json")])
        if path: self.load_draft(path)

    def open_drafts_manager(self): DraftsManager(self)
    def open_batch_pdf(self): BatchPDFWindow(self)
    def open_stats(self): StatsWindow(self)
    def open_existing_store_picker(self): ExistingStorePicker(self)

    def build_pdf_preview(self):
        try:
            out = self.pdf.build_pdf(self.serialize_state(), output_path=None, open_after=True)
            if out: self.status(f"PDF: {os.path.basename(out)}")
        except Exception as e: messagebox.showerror("PDF Error", str(e))

    def on_close(self):
        try:
            data = self.serialize_state()
            with open(AUTOSAVE_PATH,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False)
        except: pass
        self.destroy()