from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/models", tags=["models"])


PROVIDER_MODELS = {
    "openai": [
        {"id": "gpt-5.4", "name": "GPT-5.4"},
        {"id": "gpt-5.4-mini", "name": "GPT-5.4 Mini"},
        {"id": "gpt-5.4-turbo", "name": "GPT-5.4 Turbo"},
        {"id": "o3", "name": "o3"},
        {"id": "o4-mini", "name": "o4 Mini"},
    ],
    "google": [
        {"id": "gemini-3.1-pro", "name": "Gemini 3.1 Pro"},
        {"id": "gemini-3.1-flash", "name": "Gemini 3.1 Flash"},
    ],
    "anthropic": [
        {"id": "claude-4.6-opus", "name": "Claude 4.6 Opus"},
        {"id": "claude-4.6-sonnet", "name": "Claude 4.6 Sonnet"},
    ],
    "xai": [
        {"id": "grok-4", "name": "Grok 4"},
        {"id": "grok-4-mini", "name": "Grok 4 Mini"},
    ],
    "deepseek": [
        {"id": "deepseek-v4-flash", "name": "DeepSeek Chat"},
        {"id": "deepseek-v4-flash", "name": "DeepSeek Reasoner"},
    ],
    "ollama": [
        {"id": "llama3.3", "name": "Llama 3.3"},
        {"id": "qwen3", "name": "Qwen 3"},
        {"id": "mistral", "name": "Mistral"},
    ],
}


@router.get("/{provider}")
async def get_models(provider: str):
    try:
        from tradingagents.llm_clients.model_catalog import get_model_options
        merged: list[dict] = []
        seen: set[str] = set()
        for mode in ("quick", "deep"):
            for label, mid in get_model_options(provider, mode):
                if mid not in seen:
                    seen.add(mid)
                    merged.append({"id": mid, "name": label})
        if merged:
            return {"models": merged}
    except Exception:
        pass
    return {"models": PROVIDER_MODELS.get(provider, [])}
