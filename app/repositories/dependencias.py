from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.repositories.notificacion_repository import NotificacionRepository
from app.repositories.postulacion_repository import PostulacionRepository
from app.repositories.prestador_repository import PrestadorRepository
from app.repositories.post_repository import PublicacionRepository
from app.repositories.resena_repository import ResenaRepository
from app.repositories.servicio_repository import ServicioRepository
from app.repositories.usuario_repository import UsuarioRepository
from app.repositories.conversacion_repository import ConversacionRepository
from app.repositories.mensaje_repository import MensajeRepository
from app.repositories.recarga_repository import RecargaRepository


def get_publicacion_repository(
    db: AsyncSession = Depends(get_db),
) -> PublicacionRepository:
    return PublicacionRepository(db)


def get_prestador_repository(
    db: AsyncSession = Depends(get_db),
) -> PrestadorRepository:
    return PrestadorRepository(db)


def get_postulacion_repository(
    db: AsyncSession = Depends(get_db),
) -> PostulacionRepository:
    return PostulacionRepository(db)


def get_servicio_repository(
    db: AsyncSession = Depends(get_db),
) -> ServicioRepository:
    return ServicioRepository(db)


def get_usuario_repository(
    db: AsyncSession = Depends(get_db),
) -> UsuarioRepository:
    return UsuarioRepository(db)

def get_conversacion_repository(
    db: AsyncSession = Depends(get_db),
) -> ConversacionRepository:
    return ConversacionRepository(db)


def get_mensaje_repository(
    db: AsyncSession = Depends(get_db),
) -> MensajeRepository:
    return MensajeRepository(db)


def get_resena_repository(
    db: AsyncSession = Depends(get_db),
) -> ResenaRepository:
    return ResenaRepository(db)


def get_notificacion_repository(
    db: AsyncSession = Depends(get_db),
) -> NotificacionRepository:
    return NotificacionRepository(db)


def get_recarga_repository(
    db: AsyncSession = Depends(get_db),
) -> RecargaRepository:
    return RecargaRepository(db)
