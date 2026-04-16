from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from server.api.schemas import SettingsResponse, SettingsUpdate, ApiKeyInfo, ApiKeyUpdate
from server.db.database import get_session
from server.db.repositories import SettingsRepository, ApiKeyRepository
from server.utils.crypto import encrypt

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

VALID_API_KEYS = [
    "OPENAI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY",
    "XAI_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY",
    "ZHIPU_API_KEY", "OPENROUTER_API_KEY", "ALPHA_VANTAGE_API_KEY",
]


@router.get("", response_model=SettingsResponse)
async def get_settings(session: AsyncSession = Depends(get_session)):
    repo = SettingsRepository(session)
    all_settings = await repo.get_all()
    defaults = SettingsResponse()
    merged = defaults.model_dump()
    merged.update(all_settings)
    return SettingsResponse(**merged)


@router.put("", response_model=SettingsResponse)
async def update_settings(body: SettingsUpdate, session: AsyncSession = Depends(get_session)):
    repo = SettingsRepository(session)
    updates = body.model_dump(exclude_none=True)
    await repo.set_many(updates)
    return await get_settings(session)


@router.get("/api-keys", response_model=list[ApiKeyInfo])
async def get_api_keys(session: AsyncSession = Depends(get_session)):
    repo = ApiKeyRepository(session)
    return [ApiKeyInfo(**k) for k in await repo.get_all_masked()]


@router.put("/api-keys", status_code=204)
async def update_api_key(body: ApiKeyUpdate, session: AsyncSession = Depends(get_session)):
    if body.name not in VALID_API_KEYS:
        raise HTTPException(status_code=400, detail=f"Invalid key name. Must be one of: {VALID_API_KEYS}")
    repo = ApiKeyRepository(session)
    encrypted = encrypt(body.value)
    await repo.set_key(body.name, encrypted)


@router.delete("/api-keys/{name}", status_code=204)
async def delete_api_key(name: str, session: AsyncSession = Depends(get_session)):
    repo = ApiKeyRepository(session)
    deleted = await repo.delete_key(name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Key not found")
