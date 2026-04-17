"""akshare-backed vendor for Hong Kong and China A-share markets.

All public get_* functions mirror the signatures of the existing yfinance
vendor (tradingagents/dataflows/y_finance.py) so they slot directly into
VENDOR_METHODS in dataflows/interface.py.

Note: per-method imports added incrementally as tasks 4-7 land.
"""
__all__: list[str] = []
