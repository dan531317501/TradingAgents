"""akshare-backed vendor for Hong Kong and China A-share markets."""
from .stock import get_stock_data, get_indicator_window

__all__ = ["get_stock_data", "get_indicator_window"]
