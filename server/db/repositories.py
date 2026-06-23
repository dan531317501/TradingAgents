import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from server.db.models import Analysis, Setting, ApiKey


class AnalysisRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Analysis:
        if "config_snapshot" in kwargs and isinstance(kwargs["config_snapshot"], dict):
            kwargs["config_snapshot"] = json.dumps(kwargs["config_snapshot"])
        analysis = Analysis(**kwargs)
        self.session.add(analysis)
        await self.session.commit()
        await self.session.refresh(analysis)
        return analysis

    async def get_by_id(self, analysis_id: str) -> Optional[Analysis]:
        result = await self.session.execute(
            select(Analysis).where(Analysis.id == analysis_id)
        )
        return result.scalar_one_or_none()

    async def list_analyses(
        self,
        page: int = 1,
        per_page: int = 20,
        ticker: Optional[str] = None,
        status: Optional[str] = None,
        decision: Optional[str] = None,
    ) -> tuple[list[Analysis], int]:
        query = select(Analysis)
        count_query = select(func.count()).select_from(Analysis)

        if ticker:
            query = query.where(Analysis.ticker.ilike(f"%{ticker}%"))
            count_query = count_query.where(Analysis.ticker.ilike(f"%{ticker}%"))
        if status:
            query = query.where(Analysis.status == status)
            count_query = count_query.where(Analysis.status == status)
        if decision:
            query = query.where(Analysis.decision == decision)
            count_query = count_query.where(Analysis.decision == decision)

        total = (await self.session.execute(count_query)).scalar() or 0
        query = query.order_by(Analysis.created_at.desc())
        query = query.offset((page - 1) * per_page).limit(per_page)
        result = await self.session.execute(query)
        return list(result.scalars().all()), total

    async def update(self, analysis_id: str, **kwargs) -> Optional[Analysis]:
        analysis = await self.get_by_id(analysis_id)
        if not analysis:
            return None
        for key, value in kwargs.items():
            if key in ("reports", "full_state", "config_snapshot") and isinstance(value, dict):
                value = json.dumps(value, ensure_ascii=False)
            setattr(analysis, key, value)
        await self.session.commit()
        await self.session.refresh(analysis)
        return analysis

    async def delete_analysis(self, analysis_id: str) -> bool:
        result = await self.session.execute(
            delete(Analysis).where(Analysis.id == analysis_id)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_stats(self) -> dict:
        total = (await self.session.execute(
            select(func.count()).select_from(Analysis)
        )).scalar() or 0
        completed = (await self.session.execute(
            select(func.count()).select_from(Analysis).where(Analysis.status == "completed")
        )).scalar() or 0
        running = (await self.session.execute(
            select(func.count()).select_from(Analysis).where(Analysis.status == "running")
        )).scalar() or 0
        return {
            "total": total,
            "completed": completed,
            "running": running,
            "success_rate": round(completed / total, 2) if total > 0 else 0.0,
        }


class SettingsRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self) -> dict:
        result = await self.session.execute(select(Setting))
        settings = {}
        for row in result.scalars().all():
            settings[row.key] = json.loads(row.value)
        return settings

    async def get(self, key: str, default=None):
        result = await self.session.execute(
            select(Setting).where(Setting.key == key)
        )
        setting = result.scalar_one_or_none()
        if setting is None:
            return default
        return json.loads(setting.value)

    async def set(self, key: str, value) -> None:
        result = await self.session.execute(
            select(Setting).where(Setting.key == key)
        )
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = json.dumps(value)
            setting.updated_at = datetime.now(timezone.utc)
        else:
            setting = Setting(key=key, value=json.dumps(value))
            self.session.add(setting)
        await self.session.commit()

    async def set_many(self, data: dict) -> None:
        for key, value in data.items():
            await self.set(key, value)


class ApiKeyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all_masked(self) -> list[dict]:
        result = await self.session.execute(select(ApiKey))
        keys = []
        for row in result.scalars().all():
            keys.append({
                "name": row.name,
                "is_set": True,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            })
        return keys

    async def get_encrypted(self, name: str) -> Optional[str]:
        result = await self.session.execute(
            select(ApiKey).where(ApiKey.name == name)
        )
        row = result.scalar_one_or_none()
        return row.encrypted_value if row else None

    async def set_key(self, name: str, encrypted_value: str) -> None:
        result = await self.session.execute(
            select(ApiKey).where(ApiKey.name == name)
        )
        row = result.scalar_one_or_none()
        if row:
            row.encrypted_value = encrypted_value
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = ApiKey(name=name, encrypted_value=encrypted_value)
            self.session.add(row)
        await self.session.commit()

    async def delete_key(self, name: str) -> bool:
        result = await self.session.execute(
            delete(ApiKey).where(ApiKey.name == name)
        )
        await self.session.commit()
        return result.rowcount > 0
