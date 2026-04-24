from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from tradingagents.llm_clients.openai_client import OpenAIClient


def _build_tool_call() -> dict:
    return {
        "id": "call_1",
        "type": "function",
        "function": {
            "name": "get_stock_data",
            "arguments": '{"ticker":"AAPL"}',
        },
    }


def _build_deepseek_llm():
    return OpenAIClient(
        model="deepseek-v4-flash",
        provider="deepseek",
        api_key="test-key",
    ).get_llm()


def test_deepseek_chat_result_preserves_reasoning_content():
    llm = _build_deepseek_llm()

    result = llm._create_chat_result(
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "reasoning_content": "需要先查询行情再继续分析",
                        "tool_calls": [_build_tool_call()],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "model": "deepseek-v4-flash",
            "usage": {
                "prompt_tokens": 11,
                "completion_tokens": 7,
                "total_tokens": 18,
            },
        }
    )

    message = result.generations[0].message

    assert message.additional_kwargs["reasoning_content"] == "需要先查询行情再继续分析"
    assert message.tool_calls[0]["name"] == "get_stock_data"


def test_deepseek_request_payload_reinserts_reasoning_content_for_assistant_tool_call():
    llm = _build_deepseek_llm()
    assistant_message = AIMessage(
        content="",
        additional_kwargs={"reasoning_content": "工具调用前的完整思考过程"},
        tool_calls=[
            {
                "name": "get_stock_data",
                "args": {"ticker": "AAPL"},
                "id": "call_1",
                "type": "tool_call",
            }
        ],
    )

    payload = llm._get_request_payload(
        [
            HumanMessage(content="分析 AAPL"),
            assistant_message,
            ToolMessage(content="price=123", tool_call_id="call_1"),
        ]
    )

    assert payload["messages"][1]["role"] == "assistant"
    assert payload["messages"][1]["reasoning_content"] == "工具调用前的完整思考过程"
