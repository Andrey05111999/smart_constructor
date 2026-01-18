import os
import json
import datetime as dt
from dataclasses import dataclass
import typing as t

from .utils import unique_stores

# ============================== DATA MODELS ==============================

@dataclass
class DraftMeta:
    path: str
    name: str
    category: str
    store: str
    month: str
    listnum: str
    updated: str

    @property
    def search(self) -> str:
        return f"{self.name} {self.category} {self.store}".lower()

class CatalogManager:
    def __init__(self, path: str):
        self.path = path
        self.categories: dict[str,list[str]] = self._load()

    def _load(self) -> dict[str, list[str]]:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cats = data.get("categories", {})
                cleaned = {str(k).strip(): unique_stores(v) if isinstance(v, list) else [] for k,v in cats.items()}
                return dict(sorted(cleaned.items(), key=lambda kv: kv[0].lower()))
            except Exception:
                pass
        return {}

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"categories": self.categories}, f, ensure_ascii=False, indent=2)
        except Exception as e:
            # We print here, but in full UI the caller handles errors usually
            print(f"Warning: Could not save catalog: {e}")

    # CRUD Operations
    def has_cat(self, cat: str) -> bool: return cat in self.categories
    def has_store(self, cat: str, st: str) -> bool: return st in self.categories.get(cat, [])

    def ensure(self, cat: str, st: str) -> None:
        if not cat: return
        if cat not in self.categories: self.categories[cat] = []
        if st and st not in self.categories[cat]:
            self.categories[cat].append(st)
            self.categories[cat] = sorted(self.categories[cat])
        self.save()

    def add_category(self, name: str) -> bool:
        if not name or name in self.categories: return False
        self.categories[name] = []; self._sort(); self.save(); return True

    def rename_category(self, old: str, new: str) -> bool:
        if old not in self.categories or not new or new in self.categories: return False
        self.categories[new] = self.categories.pop(old); self._sort(); self.save(); return True

    def delete_category(self, name: str) -> bool:
        if name not in self.categories: return False
        del self.categories[name]; self.save(); return True

    def add_store(self, cat: str, st: str) -> bool:
        if cat not in self.categories or not st: return False
        if st in self.categories[cat]: return False
        self.categories[cat].append(st); self.categories[cat] = sorted(self.categories[cat])
        self.save(); return True

    def rename_store(self, cat: str, old: str, new: str) -> bool:
        if cat not in self.categories or old not in self.categories[cat] or not new: return False
        if new in self.categories[cat]: return False
        lst = self.categories[cat]; lst[lst.index(old)] = new; self.categories[cat] = sorted(lst)
        self.save(); return True

    def move_store(self, src_cat: str, st: str, dst_cat: str) -> bool:
        if src_cat not in self.categories or dst_cat not in self.categories: return False
        if st not in self.categories[src_cat] or st in self.categories[dst_cat]: return False
        self.categories[src_cat].remove(st)
        self.categories[dst_cat].append(st); self.categories[dst_cat] = sorted(self.categories[dst_cat])
        self._maybe_delete_empty(src_cat)
        self.save(); return True

    def delete_store(self, cat: str, st: str) -> bool:
        if cat not in self.categories or st not in self.categories[cat]: return False
        self.categories[cat].remove(st); self._maybe_delete_empty(cat); self.save(); return True

    def _maybe_delete_empty(self, cat: str):
        if cat in self.categories and not self.categories[cat]:
            del self.categories[cat]

    def _sort(self):
        self.categories = dict(sorted(self.categories.items(), key=lambda kv: kv[0].lower()))

class DraftIndex:
    """Single index for drafts to avoid repeated scanning."""
    def __init__(self, folder: str):
        self.folder = folder
        self.rows: list[DraftMeta] = []
        self.scan()

    def _safe_iso(self, ts: str) -> dt.datetime:
        try:
            return dt.datetime.fromisoformat(ts)
        except Exception:
            return dt.datetime.min

    def scan(self) -> None:
        rows: list[DraftMeta] = []
        if not os.path.exists(self.folder):
            self.rows = []
            return
            
        for name in os.listdir(self.folder):
            if not name.lower().endswith(".json"): continue
            path = os.path.join(self.folder, name)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                continue
            upd = d.get("timestamp")
            if not upd:
                try: upd = dt.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
                except Exception: upd = ""
            rows.append(DraftMeta(
                path=path, name=name,
                category=(d.get("category") or "").strip(),
                store=(d.get("store") or "").strip(),
                month=str(d.get("month") or "").zfill(2),
                listnum=str(d.get("listnum") or ""),
                updated=upd
            ))
        rows.sort(key=lambda m: self._safe_iso(m.updated), reverse=True)
        self.rows = rows

    def latest_for(self, cat: str, st: str) -> tuple[str|None, dict|None]:
        kcat, kst = (cat or "").strip().casefold(), (st or "").strip().casefold()
        best: tuple[str|None, float] = (None, -1.0)
        for m in self.rows:
            if m.category.strip().casefold()==kcat and m.store.strip().casefold()==kst:
                try:
                    mt = os.path.getmtime(m.path)
                except FileNotFoundError:
                    continue
                except Exception:
                    continue
                if mt > best[1]: best = (m.path, mt)
        if not best[0]: return None, None
        try:
            with open(best[0], "r", encoding="utf-8") as f:
                return best[0], json.load(f)
        except Exception:
            return None, None

    def find_by_key(self, category: str, store: str, month: str, listnum: str) -> str|None:
        key = (category.strip().casefold(), store.strip().casefold(), str(month).zfill(2), str(listnum).strip())
        best_path, best_mt = None, -1.0
        for m in self.rows:
            tup = (m.category.strip().casefold(), m.store.strip().casefold(), m.month, m.listnum.strip())
            if tup == key:
                try:
                    mt = os.path.getmtime(m.path)
                except FileNotFoundError:
                    continue
                except Exception:
                    continue
                if mt > best_mt: best_path, best_mt = m.path, mt
        return best_path