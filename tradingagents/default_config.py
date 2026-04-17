import os

_TRADINGAGENTS_HOME = os.path.join(os.path.expanduser("~"), ".tradingagents")

DEFAULT_CONFIG = {
    "project_dir": os.path.abspath(os.path.join(os.path.dirname(__file__), ".")),
    "results_dir": os.getenv("TRADINGAGENTS_RESULTS_DIR", os.path.join(_TRADINGAGENTS_HOME, "logs")),
    "data_cache_dir": os.getenv("TRADINGAGENTS_CACHE_DIR", os.path.join(_TRADINGAGENTS_HOME, "cache")),
    # LLM settings
    "llm_provider": "openai",
    "deep_think_llm": "gpt-5.4",
    "quick_think_llm": "gpt-5.4-mini",
    "backend_url": "https://api.openai.com/v1",
    # Provider-specific thinking configuration
    "google_thinking_level": None,
    "openai_reasoning_effort": None,
    "anthropic_effort": None,
    # Output language for analyst reports and final decision
    "output_language": "English",
    # Debate and discussion settings
    "max_debate_rounds": 1,
    "max_risk_discuss_rounds": 1,
    "max_recur_limit": 100,
    # Data vendor configuration
    # Legacy / global default vendor per category. Used when market_vendors
    # has no override for the current market+category.
    "data_vendors": {
        "core_stock_apis": "yfinance",
        "technical_indicators": "yfinance",
        "fundamental_data": "yfinance",
        "news_data": "yfinance",
    },
    # Per-market vendor chain overrides. Empty dict {} for a market means
    # "use legacy data_vendors". Comma-separated values inside the strings
    # define a fallback chain (e.g. "akshare,yfinance" tries akshare first).
    "market_vendors": {
        "CN": {
            "core_stock_apis": "akshare",
            "technical_indicators": "akshare",
            "fundamental_data": "akshare",
            "news_data": "akshare",
        },
        "HK": {
            "core_stock_apis": "akshare,yfinance",
            "technical_indicators": "akshare,yfinance",
            "fundamental_data": "akshare,yfinance",
            "news_data": "akshare",
        },
        "US": {},
    },
    # Tool-level configuration (takes precedence over category-level).
    "tool_vendors": {},
}
