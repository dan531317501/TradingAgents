from langchain_core.messages import HumanMessage, RemoveMessage

# Import tools from separate utility files
from tradingagents.agents.utils.core_stock_tools import (
    get_stock_data
)
from tradingagents.agents.utils.technical_indicators_tools import (
    get_indicators
)
from tradingagents.agents.utils.fundamental_data_tools import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement
)
from tradingagents.agents.utils.news_data_tools import (
    get_news,
    get_insider_transactions,
    get_global_news
)


def get_language_instruction() -> str:
    """Return a prompt instruction for the configured output language and Markdown formatting.

    Only applied to user-facing agents (analysts, portfolio manager).
    Internal debate agents stay in English for reasoning quality.
    """
    from tradingagents.dataflows.config import get_config
    lang = get_config().get("output_language", "English")
    parts = [
        " Format your response using Markdown with clear headings (##, ###),"
        " bullet points, bold for key figures, and tables where appropriate."
    ]
    if lang.strip().lower() != "english":
        parts.append(f" Write your entire response in {lang}.")
    return "".join(parts)


def build_instrument_context(ticker: str) -> str:
    """Describe the instrument so agents preserve exchange-qualified tickers and use market-specific vocabulary."""
    from tradingagents.dataflows.markets import (
        Market,
        detect_market,
        normalize_ticker,
        resolve_company_name,
    )

    try:
        canonical = normalize_ticker(ticker)
    except ValueError:
        canonical = ticker

    try:
        market = detect_market(canonical)
    except ValueError:
        market = Market.US

    name = resolve_company_name(canonical) if market in (Market.CN, Market.HK) else None
    name_clause = f" Company name: {name}." if name else ""

    if market == Market.CN:
        return (
            f"The instrument is `{canonical}`, listed on China A-share market "
            f"(Shanghai/Shenzhen Stock Exchange).{name_clause} "
            f"Currency: CNY. Regulator: CSRC (中国证监会). "
            f"News and disclosures are primarily in Chinese; prefer Chinese keywords "
            f"(e.g. 央行/证监会/A股/北向资金) when searching news. "
            f"Daily price limits apply (±10% main board, ±5% ST, ±20% STAR/创业板; 涨跌停制度). "
            f"Use this exact ticker `{canonical}` in every tool call, report, and recommendation."
        )

    if market == Market.HK:
        return (
            f"The instrument is `{canonical}`, listed on Hong Kong Stock Exchange (HKEX)."
            f"{name_clause} Currency: HKD. Regulator: SFC (香港证监会). "
            f"Earnings reports follow HK standards (interim & annual). "
            f"News blends English and Chinese sources; use both English and 中文 keywords. "
            f"Use this exact ticker `{canonical}` in every tool call."
        )

    # US bucket (including .T, .TO, .L, etc.)
    return (
        f"The instrument to analyze is `{canonical}`. "
        f"Use this exact ticker in every tool call, report, and recommendation, "
        f"preserving any exchange suffix (e.g. `.TO`, `.L`, `.HK`, `.T`)."
    )

def create_msg_delete():
    def delete_messages(state):
        """Clear messages and add placeholder for Anthropic compatibility"""
        messages = state["messages"]

        # Remove all messages
        removal_operations = [RemoveMessage(id=m.id) for m in messages]

        # Add a minimal placeholder message
        placeholder = HumanMessage(content="Continue")

        return {"messages": removal_operations + [placeholder]}

    return delete_messages


        
