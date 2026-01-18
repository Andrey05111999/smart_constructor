import os
import sys
import datetime as dt
import typing as t
from .config import HE_MONTHS

# ============================== UTILITIES ==============================

def unique_stores(stores: t.Iterable[str]) -> list[str]:
    seen, out = set(), []
    for s in stores or []:
        name = str(s).strip()
        if not name: continue
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            out.append(name)
    return sorted(out, key=str.lower)

def safe_filename(s: str) -> str:
    s = "".join(ch for ch in str(s) if ch.isalnum() or ch in (" ", "_", "-", ".", "(", ")", "[", "]")).strip()
    s = s.replace(" ", "_") or "draft"
    if sys.platform.startswith("win"):
        # Expanded list of reserved Windows names
        base = s.split(".")[0].upper()
        reserved = {
            "CON","PRN","AUX","NUL",
            "COM1","COM2","COM3","COM4","COM5","COM6","COM7","COM8","COM9",
            "LPT1","LPT2","LPT3","LPT4","LPT5","LPT6","LPT7","LPT8","LPT9",
        }
        if base in reserved:
            s = f"_{s}"
        s = s.rstrip(" .")
    return s or "draft"

def numbers_only(s: t.Any) -> str:
    return "".join(ch for ch in str(s) if ch.isdigit() or ch in ".,-")

def parse_int_relaxed(s: t.Any) -> int:
    try:
        s = str(s).strip().replace("\u202f","").replace(" ","")
        if not s: return 0
        if s.count(",")==1 and s.count(".")==0: s=s.replace(",",".")
        s = s.replace(",","")
        return int(round(float(s)))
    except Exception:
        return 0

def parse_float_relaxed(s: t.Any) -> float:
    try:
        s = str(s).strip().replace("\u202f","").replace(" ","").replace(",",".")
        return float(s) if s else 0.0
    except Exception:
        return 0.0

def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")

def he_month(mm: str) -> str:
    try: 
        return HE_MONTHS[max(1, min(12, int(mm))) - 1]
    except Exception: 
        return mm

def unique_path(folder: str, base: str) -> str:
    p = os.path.join(folder, base)
    if not os.path.exists(p): return p
    root, ext = os.path.splitext(base)
    i = 2
    while True:
        cand = os.path.join(folder, f"{root} ({i}){ext}")
        if not os.path.exists(cand): return cand
        i += 1