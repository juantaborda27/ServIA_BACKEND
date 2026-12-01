from typing import Optional

from fastapi import APIRouter, Depends, Header, Request

from app.dependencies.auth import get_current_user
from app.schemas.pagos import RecargaWompiCreate, VerificacionManualWompi
from app.services.dependencies import get_wompi_service
from app.services.wompi_service import WompiService

router = APIRouter(
    prefix="/pagos/wompi",
    tags=["Pagos Wompi"],
)


@router.post("/recargas")
async def iniciar_recarga_wompi(
    data: RecargaWompiCreate,
    current_user=Depends(get_current_user),
    service: WompiService = Depends(get_wompi_service),
):
    """Crea una recarga pendiente en DB y devuelve la URL de checkout de Wompi."""
    if data.solo_pruebas:
        service.verificar_entorno_pruebas()
    return await service.iniciar_recarga(
        prestador_id=str(current_user.id),
        monto=data.monto,
        redirect_url=data.redirect_url,
    )


@router.get("/recargas")
async def listar_recargas_wompi(
    current_user=Depends(get_current_user),
    service: WompiService = Depends(get_wompi_service),
):
    """Lista las recargas de saldo del prestador autenticado."""
    return await service.listar_recargas(str(current_user.id))


@router.get("/recargas/{referencia}")
async def verificar_recarga_wompi(
    referencia: str,
    current_user=Depends(get_current_user),
    service: WompiService = Depends(get_wompi_service),
):
    """Consulta el estado de una recarga y sincroniza con Wompi si sigue pendiente."""
    return await service.verificar_recarga(str(current_user.id), referencia)


@router.post("/recargas/{referencia}/verificar-prueba")
async def verificar_prueba_wompi(
    referencia: str,
    data: VerificacionManualWompi,
    current_user=Depends(get_current_user),
    service: WompiService = Depends(get_wompi_service),
):
    return await service.verificar_prueba(str(current_user.id), referencia, data.transaccion_id)


@router.post("/webhook")
async def wompi_webhook(
    request: Request,
    x_event_checksum: Optional[str] = Header(default=None),
    service: WompiService = Depends(get_wompi_service),
):
    """Endpoint público para recibir eventos de confirmación de Wompi y acreditar el saldo."""
    payload = await request.json()
    return await service.procesar_webhook(payload, header_checksum=x_event_checksum)
