import tkinter as tk
from tkinter import ttk, messagebox
import datetime as dt

from ..config import RU_MONTHS, MONTHS_KV, ROWS, MODES, ITEMS_DEFAULT
from ..utils import parse_int_relaxed, parse_float_relaxed
from .base import BaseWindow, BaseListWindow
from .dialogs import ui_showinfo

class StatsWindow(BaseWindow):
    """Monthly summary: codes, categories -> codes, and money totals."""

    # 1) Codes totals
    COL_CODES = [
        ("code", "Код", 120, "center"),
        ("buy",  "Покупка", 110, "e"),
        ("ret",  "Возврат", 110, "e"),
        ("pct",  "% возврата", 130, "e"),
        ("net",  "Итог (buy-ret)", 140, "e"),
    ]

    # 2) Categories -> Codes
    COL_CATCODES = [
        ("category", "Категория", 260, "w"),
        ("code",     "Код", 120, "center"),
        ("buy",      "Покупка", 110, "e"),
        ("ret",      "Возврат", 110, "e"),
        ("pct",      "% возврата", 130, "e"),
        ("net",      "Итог (buy-ret)", 140, "e"),
    ]

    # 3) Money
    COL_MONEY = [
        ("category", "Категория", 260, "w"),
        ("subtotal", "До скидки", 120, "e"),
        ("disc",     "Скидка", 110, "e"),
        ("after",    "После скидки", 120, "e"),
        ("vat",      "НДС", 110, "e"),
        ("total",    "Итого", 120, "e"),
    ]

    def __init__(self, app):
        super().__init__(app, "Статистика за месяц", size=(1120, 740), minsize=(1020, 680))
        wrap = ttk.Frame(self, padding=10); wrap.pack(fill=tk.BOTH, expand=True)

        # Filter Frame
        filt = ttk.Frame(wrap); filt.pack(fill=tk.X)

        # Month selection
        ttk.Label(filt, text="Месяц:").pack(side=tk.LEFT)
        self.mm = tk.StringVar(value=dt.date.today().strftime("%m"))
        self.mm_cb = ttk.Combobox(
            filt,
            state="readonly",
            values=[f"{m} - {RU_MONTHS[int(m)-1]}" for m, _ in MONTHS_KV],
            width=18
        )
        self.mm_cb.pack(side=tk.LEFT, padx=(6, 10))
        curm = self.mm.get()
        # Set initial value safely
        try:
            initial_text = f"{curm} - {RU_MONTHS[int(curm)-1]}"
        except Exception:
            initial_text = ""
        self.mm_cb.set(initial_text)
        self.mm_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_month_change())

        ttk.Button(filt, text="Обновить", style="Primary.TButton", command=self.refresh).pack(side=tk.LEFT, padx=(8, 0))

        # Category selection for per-store stats
        ttk.Label(filt, text="Категория:").pack(side=tk.LEFT, padx=(18, 4))
        self.cat_for_stores = tk.StringVar(value="(все)")
        self.cat_cb = ttk.Combobox(
            filt,
            state="readonly",
            textvariable=self.cat_for_stores,
            width=26,
            values=["(все)"],
        )
        self.cat_cb.pack(side=tk.LEFT, padx=(0, 4))

        ttk.Button(
            filt,
            text="По магазинам…",
            command=self.open_per_store_stats,
        ).pack(side=tk.LEFT, padx=(4, 0))

        self.info_var = tk.StringVar(value="")
        ttk.Label(filt, textvariable=self.info_var).pack(side=tk.RIGHT)

        # Vertical split
        pw = ttk.Panedwindow(wrap, orient="vertical"); pw.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        # 1) Codes totals
        frm1 = ttk.Frame(pw, style="Card.TFrame", padding=8)
        ttk.Label(frm1, text="Коды — общий итог (за месяц)", style="Title.TLabel").pack(anchor="w")
        f1 = ttk.Frame(frm1); f1.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.tree_codes = self._build_tree(f1, self.COL_CODES)
        pw.add(frm1, weight=1)

        # 2) Categories -> Codes
        frm2 = ttk.Frame(pw, style="Card.TFrame", padding=8)
        ttk.Label(frm2, text="Категории → коды — покупки / возвраты / % возврата / итог", style="Title.TLabel").pack(anchor="w")
        f2 = ttk.Frame(frm2); f2.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.tree_catcodes = self._build_tree(f2, self.COL_CATCODES, selectmode="extended")
        pw.add(frm2, weight=2)

        # 3) Money
        frm3 = ttk.Frame(pw, style="Card.TFrame", padding=8)
        head = ttk.Frame(frm3); head.pack(fill=tk.X)
        ttk.Label(head, text="Деньги (до скидки / скидка / после / НДС / итого)", style="Title.TLabel").pack(anchor="w")

        self.money_hint_lbl = ttk.Label(
            head,
            text="* Итоги учитывают Скидку/НДС каждого черновика отдельно.",
            foreground="#444"
        )
        self.money_hint_lbl.pack(anchor="w")

        # Money totals line with "Details" button
        self.money_full_text = ""
        money_line_frame = ttk.Frame(frm3)
        money_line_frame.pack(fill=tk.X, pady=(6, 4))

        self.money_total_lbl = ttk.Label(money_line_frame, text="", anchor="w")
        self.money_total_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.money_more_btn = ttk.Button(
            money_line_frame,
            text="Подробнее…",
            command=self._show_money_details,
        )
        self.money_more_btn.pack(side=tk.RIGHT, padx=(6, 0))
        self.money_more_btn.state(["disabled"])

        f3 = ttk.Frame(frm3); f3.pack(fill=tk.BOTH, expand=True)
        self.tree_money = self._build_tree(f3, self.COL_MONEY, selectmode="extended")
        pw.add(frm3, weight=2)

        self.refresh()

    def _set_money_line(self, text: str):
        self.money_full_text = text or ""
        short = text or ""
        MAX_CHARS = 120

        if len(short) > MAX_CHARS:
            short = short[:MAX_CHARS - 3] + "..."
            try: self.money_more_btn.state(["!disabled"])
            except Exception: pass
        else:
            try: self.money_more_btn.state(["disabled"])
            except Exception: pass

        self.money_total_lbl.configure(text=short)

    def _show_money_details(self):
        if not self.money_full_text: return
        ui_showinfo("Общий итог", self.money_full_text, parent=self)

    def _build_tree(self, parent: tk.Widget, columns: list[tuple[str, str, int, str]], selectmode="browse"):
        tree = ttk.Treeview(
            parent, columns=[c[0] for c in columns], show="headings",
            selectmode=selectmode, style="Tall.Treeview",
        )
        for key, text, w, anchor in columns:
            tree.heading(key, text=text)
            tree.column(key, width=w, anchor=anchor)
        vs = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        hs = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tree.grid(row=0, column=0, sticky="nsew"); vs.grid(row=0, column=1, sticky="ns"); hs.grid(row=1, column=0, sticky="ew")
        parent.grid_rowconfigure(0, weight=1); parent.grid_columnconfigure(0, weight=1)
        tree.tag_configure("odd", background="#fafafa"); tree.tag_configure("even", background="#ffffff")
        if selectmode == "extended":
            BaseListWindow._install_drag_select(self, tree)
        return tree

    def _on_month_change(self):
        try:
            self.mm.set(self.mm_cb.get().split(" - ")[0])
        except Exception:
            pass
        self.refresh()

    @property
    def idx(self):
        return self.app.index

    def refresh(self):
        mm = (self.mm.get() or "").zfill(2)
        self.idx.scan()
        month_rows = [r for r in self.idx.rows if r.month == mm]
        n_files = len(month_rows)
        
        # Fill categories combo
        cats_raw = sorted({(r.category or "").strip() for r in month_rows})
        cat_values = ["(все)"] + [self._display_cat(c) for c in cats_raw]
        self.cat_cb["values"] = cat_values

        cur_cat = self.cat_for_stores.get()
        if cur_cat not in cat_values:
            self.cat_for_stores.set("(все)" if cat_values else "")
        self.cat_cb.set(self.cat_for_stores.get())

        # Aggregates
        codes_stats: dict[str, dict[str, int]] = {}
        per_cat_stats: dict[str, dict[str, dict[str, int]]] = {}
        money_total = {"subtotal": 0.0, "disc": 0.0, "after": 0.0, "vat": 0.0, "total": 0.0}
        per_cat_money: dict[str, dict[str, float]] = {}

        def add_money(bucket: dict[str, float], subtotal: float, disc_pct: float, vat_pct: float):
            disc_amt = subtotal * (disc_pct / 100.0)
            after    = subtotal - disc_amt
            vat_amt  = after * (vat_pct / 100.0)
            total    = after + vat_amt
            bucket["subtotal"] += subtotal
            bucket["disc"]     += disc_amt
            bucket["after"]    += after
            bucket["vat"]      += vat_amt
            bucket["total"]    += total

        import json
        for m in month_rows:
            try:
                with open(m.path, "r", encoding="utf-8") as f:
                    state = json.load(f)
            except Exception:
                continue

            mode = (state.get("mode") or "default").strip().lower()
            edits = state.get("code_edits") or []
            saved_codes = state.get("codes") or []
            if saved_codes:
                codes = [str(c).strip() for c in saved_codes if str(c).strip()]
            elif mode in ("other", "empty"):
                codes = [str(v).strip() for v in edits if str(v).strip()] or ITEMS_DEFAULT[:]
            else:
                codes = MODES.get(mode, ITEMS_DEFAULT)[:]
            codes = codes[:4] if codes else ITEMS_DEFAULT[:]

            rows = state.get("rows") or []
            prices = state.get("prices") or {}

            # Local counts
            per_code_local = {c: {"buy": 0, "ret": 0} for c in codes}
            for r in rows[:ROWS]:
                items = r.get("items") or {}
                for c in codes:
                    it = items.get(c, {})
                    b  = parse_int_relaxed(it.get("buy"))
                    rt = parse_int_relaxed(it.get("ret"))
                    per_code_local[c]["buy"] += b
                    per_code_local[c]["ret"] += rt

            subtotal = 0.0
            for c, pair in per_code_local.items():
                net   = pair["buy"] - pair["ret"]
                price = parse_float_relaxed(prices.get(c, "0"))
                subtotal += net * price

            disc_pct = max(0.0, min(100.0, parse_float_relaxed(state.get("discount") or 0.0)))
            vat_pct  = max(0.0, min(100.0, parse_float_relaxed(state.get("vat") or 0.0)))
            cat = (state.get("category") or "").strip() or "(без категории)"

            # Aggregate
            for c, pair in per_code_local.items():
                cs = codes_stats.setdefault(c, {"buy": 0, "ret": 0})
                cs["buy"] += pair["buy"]
                cs["ret"] += pair["ret"]

                per_cat_stats.setdefault(cat, {})
                pcs = per_cat_stats[cat].setdefault(c, {"buy": 0, "ret": 0})
                pcs["buy"] += pair["buy"]
                pcs["ret"] += pair["ret"]

            add_money(money_total, subtotal, disc_pct, vat_pct)
            per_cat_money.setdefault(cat, {"subtotal": 0.0, "disc": 0.0, "after": 0.0, "vat": 0.0, "total": 0.0})
            add_money(per_cat_money[cat], subtotal, disc_pct, vat_pct)

        total_buy_qty = sum(p["buy"] for p in codes_stats.values())
        total_ret_qty = sum(p["ret"] for p in codes_stats.values())
        total_ret_pct = (total_ret_qty / total_buy_qty * 100.0) if total_buy_qty > 0 else 0.0

        try:
            m_name = RU_MONTHS[int(mm)-1]
        except:
            m_name = mm

        self.info_var.set(f"Файлов за {mm} ({m_name}): {n_files}  |  Кодов в месяце: {len(codes_stats)}")
        
        # 1) Codes
        code_rows = []
        for code, pair in codes_stats.items():
            buy = pair["buy"]; ret = pair["ret"]
            pct_returns = (ret / buy * 100.0) if buy > 0 else 0.0
            net = buy - ret
            code_rows.append((code, buy, ret, pct_returns, net))

        code_rows.sort(key=lambda x: (-x[4], x[0]))
        self._fill_tree_codes(self.tree_codes, code_rows)

        # 2) Cat -> Codes
        catcode_rows = []
        for cat in sorted(per_cat_stats.keys(), key=str.lower):
            for code in sorted(per_cat_stats[cat].keys()):
                pair = per_cat_stats[cat][code]
                buy = pair["buy"]; ret = pair["ret"]
                pct_returns = (ret / buy * 100.0) if buy > 0 else 0.0
                net = buy - ret
                catcode_rows.append((cat, code, buy, ret, pct_returns, net))

        self._fill_tree_catcodes(catcode_rows)

        # 3) Money
        money_line = self._format_money_line("Общий итог", money_total)
        money_line += (
            f"  |  Σ покупка: {total_buy_qty}  |  "
            f"Σ возврат: {total_ret_qty}  |  "
            f"% возврата за месяц: {total_ret_pct:.1f}%"
        )
        self._set_money_line(money_line)
        self._fill_tree_money(per_cat_money)

    def _display_cat(self, raw: str) -> str:
        return raw if raw else "(без категории)"

    def _raw_cat(self, disp: str) -> str:
        return "" if disp == "(без категории)" else disp

    def open_per_store_stats(self):
        mm = (self.mm.get() or "").zfill(2)
        disp = self.cat_for_stores.get() or ""
        if not disp or disp == "(все)":
            messagebox.showinfo("Статистика по магазинам", "Сначала выберите категорию.")
            return

        raw_cat = self._raw_cat(disp)
        self.idx.scan()
        month_rows = [
            r for r in self.idx.rows
            if r.month == mm and (r.category or "").strip() == raw_cat
        ]
        if not month_rows:
            try: m_name = RU_MONTHS[int(mm)-1]
            except: m_name = mm
            messagebox.showinfo(
                "Статистика по магазинам",
                f"Нет черновиков за {mm} ({m_name}) для категории «{disp}».",
            )
            return

        import json
        per_store: dict[str, dict[str, dict[str, int]]] = {}

        for m in month_rows:
            try:
                with open(m.path, "r", encoding="utf-8") as f:
                    state = json.load(f)
            except Exception:
                continue

            store = (state.get("store") or m.store or "").strip() or "(без названия)"
            mode = (state.get("mode") or "default").strip().lower()
            edits = state.get("code_edits") or []
            saved_codes = state.get("codes") or []

            if saved_codes:
                codes = [str(c).strip() for c in saved_codes if str(c).strip()]
            elif mode in ("other", "empty"):
                codes = [str(v).strip() for v in edits if str(v).strip()] or ITEMS_DEFAULT[:]
            else:
                codes = MODES.get(mode, ITEMS_DEFAULT)

            codes = (codes or ITEMS_DEFAULT)[:4]

            rows = state.get("rows") or []
            for r in rows[:ROWS]:
                items = r.get("items") or {}
                for code in codes:
                    it = items.get(code, {})
                    b = parse_int_relaxed(it.get("buy"))
                    rt = parse_int_relaxed(it.get("ret"))
                    if b == 0 and rt == 0:
                        continue
                    store_map = per_store.setdefault(store, {})
                    pair = store_map.setdefault(code, {"buy": 0, "ret": 0})
                    pair["buy"] += b
                    pair["ret"] += rt

        if not per_store:
            messagebox.showinfo("Статистика по магазинам", "Нет данных по кодам для выбранной категории и месяца.")
            return

        try: m_name = RU_MONTHS[int(mm)-1]
        except: m_name = mm
        month_title = self.mm_cb.get() or f"{mm} - {m_name}"
        StoreStatsWindow(self.app, month_title, disp, per_store)

    # ---- Fill helpers
    def _fill_tree_codes(self, tree: ttk.Treeview, rows: list[tuple[str, int, int, float, int]]):
        tree.delete(*tree.get_children())
        for i, (code, buy, ret, pct, net) in enumerate(rows):
            tree.insert(
                "", "end",
                values=(code, str(buy), str(ret), f"{pct:.1f}%", str(net)),
                tags=("even",) if i % 2 == 0 else ("odd",),
            )

    def _fill_tree_catcodes(self, rows: list[tuple[str, str, int, int, float, int]]):
        tr = self.tree_catcodes
        tr.delete(*tr.get_children())
        for i, (cat, code, buy, ret, pct, net) in enumerate(rows):
            tr.insert(
                "", "end",
                values=(cat, code, str(buy), str(ret), f"{pct:.1f}%", str(net)),
                tags=("even",) if i % 2 == 0 else ("odd",),
            )

    def _fill_tree_money(self, per_cat_money: dict[str, dict[str, float]]):
        tr = self.tree_money
        tr.delete(*tr.get_children())
        cats = sorted(per_cat_money.keys(), key=str.lower)
        for i, cat in enumerate(cats):
            b = per_cat_money[cat]
            tr.insert(
                "", "end",
                values=(
                    cat,
                    f"{b['subtotal']:.2f}",
                    f"-{b['disc']:.2f}",
                    f"{b['after']:.2f}",
                    f"{b['vat']:.2f}",
                    f"{b['total']:.2f}",
                ),
                tags=("even",) if i % 2 == 0 else ("odd",),
            )

    def _format_money_line(self, title: str, b: dict[str, float]) -> str:
        return (
            f"{title}: "
            f"До скидки {b['subtotal']:.2f}  |  "
            f"Скидка -{b['disc']:.2f}  |  "
            f"После скидки {b['after']:.2f}  |  "
            f"НДС {b['vat']:.2f}  |  "
            f"Итого {b['total']:.2f}"
        )

class StoreStatsWindow(BaseListWindow):
    """Stats per store: Store x Code."""

    COLS = [
        ("store", "Магазин", 260, "w"),
        ("code",  "Код", 100, "center"),
        ("buy",   "Покупка", 110, "e"),
        ("ret",   "Возврат", 110, "e"),
        ("pct",   "% возврата", 130, "e"),
        ("net",   "Итог (buy-ret)", 140, "e"),
    ]

    def __init__(
        self,
        app,
        month_title: str,
        category_display: str,
        per_store: dict[str, dict[str, dict[str, int]]],
    ):
        title = f"Статистика по магазинам — {category_display} — {month_title}"
        super().__init__(app, title, size=(1050, 640), minsize=(920, 580))

        wrap = ttk.Frame(self, padding=10)
        wrap.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            wrap,
            text=f"Категория: {category_display}   |   Период: {month_title}",
            style="Title.TLabel",
        ).pack(anchor="w")

        mid = ttk.Frame(wrap, padding=(0, 8, 0, 0))
        mid.pack(fill=tk.BOTH, expand=True)

        self.tree = self.build_tree(mid, self.COLS, selectmode="extended")

        rows: list[tuple[str, str, int, int, float, int]] = []
        for store in sorted(per_store.keys(), key=str.lower):
            code_map = per_store[store]
            for code in sorted(code_map.keys()):
                pair = code_map[code]
                buy = pair.get("buy", 0)
                ret = pair.get("ret", 0)
                pct = (ret / buy * 100.0) if buy > 0 else 0.0
                net = buy - ret
                rows.append((store, code, buy, ret, pct, net))

        for i, (store, code, buy, ret, pct, net) in enumerate(rows):
            self.tree.insert(
                "", "end",
                values=(store, code, str(buy), str(ret), f"{pct:.1f}%", str(net)),
                tags=("even",) if i % 2 == 0 else ("odd",),
            )

        ttk.Label(
            wrap,
            text=f"Магазинов: {len(per_store)}   |   Строк: {len(rows)}",
        ).pack(anchor="w", pady=(4, 0))