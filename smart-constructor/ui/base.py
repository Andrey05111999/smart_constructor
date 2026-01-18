import sys
import tkinter as tk
from tkinter import ttk
import typing as t

class BaseWindow(tk.Toplevel):
    def __init__(self, app, title: str, size=(900,600), minsize=(800,520)):
        super().__init__(app)
        self.app = app
        self.title(title)
        self.transient(app)
        try: self.grab_set()
        except Exception: pass
        try:
            self.update_idletasks()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w = max(size[0], int(sw*0.75))
            h = max(size[1], int(sh*0.75))
            x, y = (sw-w)//2, (sh-h)//2
            self.geometry(f"{w}x{h}+{x}+{y}")
            self.minsize(minsize[0], minsize[1])
        except Exception:
            self.geometry(f"{size[0]}x{size[1]}")
            self.minsize(minsize[0], minsize[1])

class BaseListWindow(BaseWindow):
    def build_tree(self, parent: tk.Widget, columns: list[tuple[str,str,int,str]], selectmode="browse"):
        tree = ttk.Treeview(
            parent,
            columns=[c[0] for c in columns],
            show="headings",
            selectmode=selectmode,
            style="Tall.Treeview",
        )

        # columns/headers
        for key, text, w, anchor in columns:
            tree.heading(key, text=text)
            tree.column(key, width=w, anchor=anchor)

        # scrollbars
        vs = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        hs = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)

        # layout
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        # zebra tags
        try:
            tree.tag_configure("odd",  background="#fafafa")
            tree.tag_configure("even", background="#ffffff")
        except Exception:
            pass

        if selectmode == "extended":
            BaseListWindow._install_drag_select(self, tree)
        return tree

    @staticmethod
    def _install_drag_select(owner, tree: ttk.Treeview):
        """
        Mouse drag range-selection logic.
        """
        state = {"anchor": None, "dragging": False}

        def _items():
            return list(tree.get_children(""))

        def _set_range(to_iid):
            items = _items()
            if state["anchor"] not in items or to_iid not in items:
                return
            ia = items.index(state["anchor"]); ic = items.index(to_iid)
            lo, hi = sorted((ia, ic))
            sel = items[lo:hi+1]
            tree.selection_set(sel)
            tree.focus(items[ic])

        def _ctrl_pressed(ev):
            return bool(ev.state & 0x0004) or (sys.platform == "darwin" and bool(ev.state & 0x0008))

        def _shift_pressed(ev):
            return bool(ev.state & 0x0001)

        def on_button1(event):
            iid = tree.identify_row(event.y)
            if not iid:
                try: tree.selection_remove(_items())
                except Exception: pass
                state["anchor"] = None
                state["dragging"] = False
                return "break"

            if _shift_pressed(event) and state["anchor"]:
                _set_range(iid)
            else:
                state["anchor"] = iid
                if _ctrl_pressed(event):
                    if iid in tree.selection(): tree.selection_remove(iid)
                    else: tree.selection_add(iid)
                else:
                    tree.selection_set(iid)
                tree.focus(iid)

            state["dragging"] = True
            return "break"

        def on_motion(event):
            if not state["dragging"] or not state["anchor"]:
                return
            iid = tree.identify_row(event.y)
            if iid:
                _set_range(iid)
            if event.y < 0:
                tree.yview_scroll(-1, "units")
            elif event.y > tree.winfo_height():
                tree.yview_scroll(1, "units")
            return "break"

        def on_release(_event):
            state["dragging"] = False
            return "break"

        tree.bind("<Button-1>", on_button1, add="+")
        tree.bind("<B1-Motion>", on_motion, add="+")
        tree.bind("<ButtonRelease-1>", on_release, add="+")