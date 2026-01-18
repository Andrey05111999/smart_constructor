import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from tkinter import font as tkfont
import typing as t

# Constants for labels/buttons
RU_BT = {"ok": "ОК", "yes": "Да", "no": "Нет", "cancel": "Отмена"}
ICON_EMOJI = {"info": "ℹ️", "warning": "⚠️", "error": "⛔", "question": "❓"}

def _default_parent():
    try:
        r = tk._default_root
        if r and r.winfo_exists():
            return r
    except Exception:
        pass
    return None

class NiceDialog(tk.Toplevel):
    def __init__(self, parent, title, message, kind="info", buttons=("ok",), default="ok"):
        super().__init__(parent or _default_parent())
        self.withdraw()
        self.title(title or "")
        self.transient(parent or _default_parent())
        try: self.grab_set()
        except Exception: pass

        # Center
        self.update_idletasks()
        p = parent or _default_parent()
        pw = p.winfo_width() if p else 800
        ph = p.winfo_height() if p else 600
        px = p.winfo_rootx() if p else 100
        py = p.winfo_rooty() if p else 100
        self.geometry(f"+{px + pw//2 - 260}+{py + ph//2 - 120}")
        self.resizable(False, False)

        base = tkfont.nametofont("TkDefaultFont")
        title_font = (base.actual("family"), max(12, base.actual("size")+1), "bold")

        wrap = ttk.Frame(self, padding=12, style="Card.TFrame")
        wrap.pack(fill=tk.BOTH, expand=True)

        head = ttk.Frame(wrap); head.pack(fill=tk.X)
        ttk.Label(head, text=ICON_EMOJI.get(kind, "ℹ️"), font=(base.actual("family"), 24)).pack(side=tk.LEFT, padx=(0,10))
        ttk.Label(head, text=title or "", font=title_font).pack(side=tk.LEFT, anchor="w")

        body = ttk.Frame(wrap); body.pack(fill=tk.BOTH, expand=True, pady=(8,2))
        msg = ttk.Label(body, text=str(message or ""), wraplength=520, justify="left")
        msg.pack(anchor="w")

        btns = ttk.Frame(wrap); btns.pack(fill=tk.X, pady=(10,0))
        self.result = None
        def make_cmd(code):
            return lambda: self._close_with(code)

        for code in buttons:
            b = ttk.Button(btns, text=RU_BT.get(code, code), command=make_cmd(code))
            b.pack(side=tk.RIGHT, padx=(6,0))
            if code == default:
                self.bind("<Return>", lambda _e: self._close_with(code))
                b.focus_set()

        self.bind("<Escape>", lambda _e: self._close_with("cancel" if "cancel" in buttons else default))
        self.deiconify()
        try: self.lift()
        except Exception: pass
        self.wait_window(self)

    def _close_with(self, code):
        self.result = code
        try: self.grab_release()
        except Exception: pass
        self.destroy()

def ui_showinfo(title, message, parent=None):
    NiceDialog(parent, title, message, kind="info", buttons=("ok",), default="ok")
    return True

def ui_showwarning(title, message, parent=None):
    NiceDialog(parent, title, message, kind="warning", buttons=("ok",), default="ok")
    return True

def ui_showerror(title, message, parent=None):
    NiceDialog(parent, title, message, kind="error", buttons=("ok",), default="ok")
    return True

def ui_askyesno(title, message, parent=None):
    dlg = NiceDialog(parent, title, message, kind="question", buttons=("yes","no"), default="yes")
    return dlg.result == "yes"

# Nice askstring replacement
class NicePromptDialog(tk.Toplevel):
    def __init__(self, parent, title, prompt, initialvalue=""):
        super().__init__(parent or _default_parent())
        self.withdraw()
        self.title(title or "")
        self.transient(parent or _default_parent())
        try: self.grab_set()
        except Exception: pass
        self.result = None

        base = tkfont.nametofont("TkDefaultFont")
        title_font = (base.actual("family"), max(12, base.actual("size")+1), "bold")

        wrap = ttk.Frame(self, padding=12, style="Card.TFrame"); wrap.pack(fill=tk.BOTH, expand=True)
        ttk.Label(wrap, text=title or "", font=title_font).pack(anchor="w")
        ttk.Label(wrap, text=str(prompt or ""), wraplength=520, justify="left").pack(anchor="w", pady=(8,4))

        self.var = tk.StringVar(value=initialvalue or "")
        ent = ttk.Entry(wrap, textvariable=self.var, width=48)
        ent.pack(fill=tk.X)
        ent.focus_set()

        btns = ttk.Frame(wrap); btns.pack(fill=tk.X, pady=(10,0))
        ttk.Button(btns, text=RU_BT["ok"], command=self._ok).pack(side=tk.RIGHT, padx=(6,0))
        ttk.Button(btns, text=RU_BT["cancel"], command=self._cancel).pack(side=tk.RIGHT)

        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())

        # Center
        self.update_idletasks()
        p = parent or _default_parent()
        pw = p.winfo_width() if p else 800
        ph = p.winfo_height() if p else 600
        px = p.winfo_rootx() if p else 100
        py = p.winfo_rooty() if p else 100
        self.geometry(f"+{px + pw//2 - 260}+{py + ph//2 - 120}")
        self.deiconify(); 
        try: self.lift()
        except Exception: pass
        self.wait_window(self)

    def _ok(self):
        v = (self.var.get() or "").strip()
        self.result = v if v != "" else ""
        try: self.grab_release()
        except Exception: pass
        self.destroy()

    def _cancel(self):
        self.result = None
        try: self.grab_release()
        except Exception: pass
        self.destroy()

def askstring_ru(title, prompt, initialvalue="", parent=None):
    dlg = NicePromptDialog(parent, title, prompt, initialvalue)
    return dlg.result

# Nice Combo Dialog
class NiceComboDialog(tk.Toplevel):
    def __init__(self, parent, title: str, prompt: str, options: list[str], initial: str|None=None):
        super().__init__(parent or _default_parent())
        self.withdraw()
        self.title(title or "")
        self.transient(parent or _default_parent())
        try: self.grab_set()
        except Exception: pass
        self.result = None

        base = tkfont.nametofont("TkDefaultFont")
        title_font = (base.actual("family"), max(12, base.actual("size")+1), "bold")

        wrap = ttk.Frame(self, padding=12, style="Card.TFrame"); wrap.pack(fill=tk.BOTH, expand=True)
        ttk.Label(wrap, text=title or "", font=title_font).pack(anchor="w")
        ttk.Label(wrap, text=str(prompt or ""), wraplength=520, justify="left").pack(anchor="w", pady=(8,4))

        self.var = tk.StringVar(value=initial or (options[0] if options else ""))
        cb = ttk.Combobox(wrap, state="readonly", values=options, textvariable=self.var, width=48)
        cb.pack(fill=tk.X)
        cb.focus_set()

        btns = ttk.Frame(wrap); btns.pack(fill=tk.X, pady=(10,0))
        ttk.Button(btns, text=RU_BT["ok"], command=self._ok).pack(side=tk.RIGHT, padx=(6,0))
        ttk.Button(btns, text=RU_BT["cancel"], command=self._cancel).pack(side=tk.RIGHT)

        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())

        # Center
        self.update_idletasks()
        p = parent or _default_parent()
        pw = p.winfo_width() if p else 800
        ph = p.winfo_height() if p else 600
        px = p.winfo_rootx() if p else 100
        py = p.winfo_rooty() if p else 100
        self.geometry(f"+{px + pw//2 - 260}+{py + ph//2 - 120}")
        self.deiconify()
        try: self.lift()
        except Exception: pass
        self.wait_window(self)

    def _ok(self):
        self.result = (self.var.get() or "").strip()
        try: self.grab_release()
        except Exception: pass
        self.destroy()

    def _cancel(self):
        self.result = None
        try: self.grab_release()
        except Exception: pass
        self.destroy()

def askcombo_ru(title: str, prompt: str, options: list[str], initial: str|None=None, parent=None) -> str|None:
    dlg = NiceComboDialog(parent, title, prompt, options, initial)
    return dlg.result

# =========================================================================
# SHIMS for messagebox/simpledialog
# =========================================================================

# Keep originals
_ORIG_MB_SHOWINFO    = messagebox.showinfo
_ORIG_MB_SHOWWARN    = messagebox.showwarning
_ORIG_MB_SHOWERROR   = messagebox.showerror
_ORIG_MB_ASKYESNO    = messagebox.askyesno
_ORIG_SD_ASKSTRING   = simpledialog.askstring

_IN_DIALOG = False

def _with_guard(fn, fallback):
    def _inner(*args, **kw):
        global _IN_DIALOG
        if _IN_DIALOG:
            return fallback(*args, **kw)
        try:
            _IN_DIALOG = True
            return fn(*args, **kw)
        finally:
            _IN_DIALOG = False
    return _inner

def _extract_tm(args, kw):
    title = args[0] if len(args) > 0 else kw.get("title", "")
    message = args[1] if len(args) > 1 else kw.get("message", "")
    return str(title), str(message)

def _merge_detail(msg, kw):
    detail = kw.get("detail")
    if detail:
        return f"{msg}\n\n{detail}"
    return msg

def _get_parent(kw):
    return kw.get("parent")

def _shim_showinfo(*args, **kw):
    t, m = _extract_tm(args, kw)
    m = _merge_detail(m, kw)
    try: return bool(ui_showinfo(t, m, parent=_get_parent(kw)))
    except Exception: return _ORIG_MB_SHOWINFO(*args, **kw)

def _shim_showwarning(*args, **kw):
    t, m = _extract_tm(args, kw)
    m = _merge_detail(m, kw)
    try: return bool(ui_showwarning(t, m, parent=_get_parent(kw)))
    except Exception: return _ORIG_MB_SHOWWARN(*args, **kw)

def _shim_showerror(*args, **kw):
    t, m = _extract_tm(args, kw)
    m = _merge_detail(m, kw)
    try: return bool(ui_showerror(t, m, parent=_get_parent(kw)))
    except Exception: return _ORIG_MB_SHOWERROR(*args, **kw)

def _shim_askyesno(*args, **kw):
    t, m = _extract_tm(args, kw)
    m = _merge_detail(m, kw)
    try:
        ans = ui_askyesno(t, m, parent=_get_parent(kw))
        return bool(ans)
    except Exception:
        ans = _ORIG_MB_ASKYESNO(*args, **kw)
        return bool(ans)

def _shim_askstring(*args, **kw):
    if "show" in kw and kw.get("show"):
        return _ORIG_SD_ASKSTRING(*args, **kw)
    title = args[0] if len(args) > 0 else kw.get("title", "")
    prompt = args[1] if len(args) > 1 else kw.get("prompt", "")
    initial = kw.get("initialvalue", "")
    try:
        return askstring_ru(title, prompt, initialvalue=initial, parent=_get_parent(kw))
    except Exception:
        return _ORIG_SD_ASKSTRING(*args, **kw)

# Apply patches
messagebox.showinfo    = _with_guard(_shim_showinfo,  _ORIG_MB_SHOWINFO)
messagebox.showwarning = _with_guard(_shim_showwarning, _ORIG_MB_SHOWWARN)
messagebox.showerror   = _with_guard(_shim_showerror,  _ORIG_MB_SHOWERROR)
messagebox.askyesno    = _with_guard(_shim_askyesno,   _ORIG_MB_ASKYESNO)
simpledialog.askstring = _with_guard(_shim_askstring,  _ORIG_SD_ASKSTRING)