from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recarga_saldo import RecargaSaldo


class RecargaRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: dict) -> RecargaSaldo:
        recarga = RecargaSaldo(**data)
        self.db.add(recarga)
        await self.db.commit()
        await self.db.refresh(recarga)
        return recarga

    async def get_by_referencia(
        self, referencia: str, for_update: bool = False
    ) -> Optional[RecargaSaldo]:
        stmt = select(RecargaSaldo).where(RecargaSaldo.referencia == referencia)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_prestador(
        self, prestador_id: str, limit: int = 20
    ) -> list[RecargaSaldo]:
        stmt = (
            select(RecargaSaldo)
            .where(RecargaSaldo.prestador_id == prestador_id)
            .order_by(RecargaSaldo.created_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
