import os
import sys

# ============================== PATHS & CONSTANTS ==============================

def app_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

# Adjust based on where config.py is located relative to the root
# Since config.py is in pdf_project/, APP_DIR is that folder.
APP_DIR = app_base_dir()

DATA_PATH      = os.path.join(APP_DIR, "stores_data.json")
DRAFTS_DIR     = os.path.join(APP_DIR, "drafts")
AUTOSAVE_PATH  = os.path.join(APP_DIR, "autosave.json")

# Ensure drafts directory exists
os.makedirs(DRAFTS_DIR, exist_ok=True)

# Date & Text Constants
RU_MONTHS = ["Январь","Февраль","Март","Апрель","Май","Июнь",
             "Июль","Август","Сентябрь","Октябрь","Ноябрь","Декабрь"]
HE_MONTHS = ["ינואר","פברואר","מרץ","אפריל","מאי","יוני",
             "יולי","אוגוסט","ספטמבר","אוקטובר","נובמבר","דצמבר"]
MONTHS_KV = [(f"{i:02d}", RU_MONTHS[i-1]) for i in range(1,13)]

# Codes / Items Defaults
ITEMS_DEFAULT = ["1558","3056","3825","3849"]
ITEMS_TBILISI = ["1558","3056","3825","3832"]
MODES = {
    "default": ITEMS_DEFAULT, 
    "tbilisi": ITEMS_TBILISI, 
    "empty": ITEMS_DEFAULT, 
    "other": ITEMS_DEFAULT
}

ROWS = 35
DATE_FMT = "%d.%m.%Y"