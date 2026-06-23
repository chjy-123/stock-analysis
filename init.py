"""Initialize local data directories and Tushare client."""
import os
from pathlib import Path

import pandas as pd
import tushare as ts

from config import DATA_DIR, TOKEN

pd.set_option("display.max_columns", 25)
pd.set_option("display.width", 150)
pd.set_option("display.max_rows", 60)

DATA_PATH = Path(DATA_DIR)
for subdir in ["daily", "index", "sector", "fundamental"]:
    (DATA_PATH / subdir).mkdir(parents=True, exist_ok=True)

print(f"[OK] Data directories ready under {DATA_PATH}")

if not TOKEN:
    raise RuntimeError("TUSHARE_TOKEN is not set. Set it before initializing Tushare.")

pro = ts.pro_api(TOKEN)
print(f"[OK] Tushare {ts.__version__} initialized")


def get_pro():
    return pro


if __name__ == "__main__":
    cal = pro.trade_cal(exchange="SSE", start_date="20260601", end_date="20260630")
    trading_days = cal[cal["is_open"] == 1]["cal_date"].tolist()
    print(f"\nJune 2026 trading days ({len(trading_days)}): {trading_days}")
