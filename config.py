"""
Application configuration for the stock-analysis project.

Secrets are read from environment variables. Keep real API keys out of source
control and set them in your shell, a local .env loader, or the hosting
environment.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# Tushare API Token
TOKEN = _env("TUSHARE_TOKEN")

# DeepSeek AI analysis configuration
DEEPSEEK_API_KEY = _env("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = _env("DEEPSEEK_MODEL", "deepseek-chat")

# iFinD MCP financial data service
IFIND_MCP_KEY = _env("IFIND_MCP_KEY")
IFIND_MCP_ENDPOINT = _env("IFIND_MCP_ENDPOINT", "https://api-mcp.51ifind.com")

# Data storage path. Defaults to this repository's data directory.
DATA_DIR = _env("STOCK_ANALYSIS_DATA_DIR", str(BASE_DIR / "data"))

# Common index codes
INDICES = {
    "000001.SH": "SSE Composite",
    "000300.SH": "CSI 300",
    "000016.SH": "SSE 50",
    "000905.SH": "CSI 500",
    "000688.SH": "STAR 50",
    "399001.SZ": "SZSE Component",
    "399006.SZ": "ChiNext Index",
}

# Shenwan level-1 industry codes
SW_L1_CODES = {
    "110000": "Agriculture",
    "120000": "Mining",
    "130000": "Chemicals",
    "140000": "Steel",
    "150000": "Nonferrous Metals",
    "160000": "Electronics",
    "170000": "Home Appliances",
    "180000": "Food & Beverage",
    "190000": "Textile & Apparel",
    "200000": "Light Manufacturing",
    "210000": "Pharmaceuticals",
    "220000": "Utilities",
    "230000": "Transportation",
    "240000": "Real Estate",
    "250000": "Commerce & Retail",
    "260000": "Leisure Services",
    "270000": "Conglomerates",
    "280000": "Building Materials",
    "290000": "Construction & Decoration",
    "300000": "Electrical Equipment",
    "310000": "Defense",
    "320000": "Computer",
    "330000": "Media",
    "340000": "Communications",
    "350000": "Banking",
    "360000": "Non-bank Finance",
    "370000": "Automobile",
    "380000": "Machinery",
    "390000": "Steel",
}
