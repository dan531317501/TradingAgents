from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_global_news,
    get_language_instruction,
    get_news,
)
from tradingagents.dataflows.markets import Market, detect_market


_MARKET_NEWS_HINTS = {
    Market.US: (
        " Search keywords: 'Federal Reserve', 'inflation', 'earnings',"
        " the company's English name."
    ),
    Market.CN: (
        " 搜索关键词建议: 央行、证监会、外资流入、北向资金、行业政策、公司中文名 (if available)."
        " Pay attention to A-share specific events: 涨跌停、停牌、分红送转、ST 风险预警."
    ),
    Market.HK: (
        " 搜索关键词建议: 香港金管局、南向资金、恒生指数成分股变动、公司中英文名."
        " Pay attention to HK-specific events: 配股、回购、股权激励、Stock Connect 资金流向."
    ),
}


def create_news_analyst(llm):
    def news_analyst_node(state):
        current_date = state["trade_date"]
        ticker = state["company_of_interest"]
        instrument_context = build_instrument_context(ticker)
        try:
            market = detect_market(ticker)
        except ValueError:
            market = Market.US
        market_hint = _MARKET_NEWS_HINTS.get(market, _MARKET_NEWS_HINTS[Market.US])

        tools = [get_news, get_global_news]

        system_message = (
            "You are a news researcher tasked with analyzing recent news and trends "
            "over the past week. Please write a comprehensive report of the current "
            "state of the world that is relevant for trading and macroeconomics. "
            "Use the available tools: get_news(ticker, start_date, end_date) for "
            "company-specific or targeted news searches, and get_global_news("
            "curr_date, look_back_days, limit) for broader macroeconomic news. "
            "Provide specific, actionable insights with supporting evidence to help "
            "traders make informed decisions."
            + market_hint
            + " Make sure to append a Markdown table at the end of the report to "
            "organize key points in the report, organized and easy to read."
            + get_language_instruction()
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful AI assistant, collaborating with other assistants."
                    " Use the provided tools to progress towards answering the question."
                    " If you are unable to fully answer, that's OK; another assistant with different tools"
                    " will help where you left off. Execute what you can to make progress."
                    " If you or any other assistant has the FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** or deliverable,"
                    " prefix your response with FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** so the team knows to stop."
                    " You have access to the following tools: {tool_names}.\n{system_message}"
                    "For your reference, the current date is {current_date}. {instrument_context}",
                ),
                MessagesPlaceholder(variable_name="messages"),
            ]
        )

        prompt = prompt.partial(system_message=system_message)
        prompt = prompt.partial(tool_names=", ".join([tool.name for tool in tools]))
        prompt = prompt.partial(current_date=current_date)
        prompt = prompt.partial(instrument_context=instrument_context)

        chain = prompt | llm.bind_tools(tools)
        result = chain.invoke(state["messages"])

        report = ""
        if len(result.tool_calls) == 0:
            report = result.content

        return {"messages": [result], "news_report": report}

    return news_analyst_node
