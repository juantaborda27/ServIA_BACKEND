import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select

from app.core.config import (
    WOMPI_API_URL,
    WOMPI_CHECKOUT_URL,
    WOMPI_ENVIRONMENT,
    WOMPI_EVENTS_SECRET,
    WOMPI_INTEGRITY_SECRET,
    WOMPI_PRIVATE_KEY,
    WOMPI_PUBLIC_KEY,
    WOMPI_REDIRECT_URL,
)
from app.models.notificacion import Notificacion
from app.models.prestador import Prestador
from app.repositories.prestador_repository import PrestadorRepository
from app.repositories.recarga_repository import RecargaRepository

MIN_RECHARGE_COP = 10_000

WOMPI_STATUS_MAP = {
    "APPROVED": "aprobada",
    "DECLINED": "rechazada",
    "VOIDED": "anulada",
    "ERROR": "error",
    "PENDING": "pendiente",
}


class WompiService:

    def __init__(
        self,
        recarga_repository: RecargaRepository,
        prestador_repository: PrestadorRepository,
    ):
        self.recarga_repository = recarga_repository
        self.prestador_repository = prestador_repository

    @staticmethod
    def verificar_entorno_pruebas():
        if (
            WOMPI_ENVIRONMENT.lower() != "sandbox"
            or WOMPI_API_URL != "https://sandbox.wompi.co/v1"
            or not (WOMPI_PUBLIC_KEY or "").startswith("pub_test_")
            or not (WOMPI_PRIVATE_KEY or "").startswith("prv_test_")
        ):
            raise HTTPException(status_code=403, detail="La confirmación manual requiere Wompi Sandbox.")

    async def verificar_prueba(self, prestador_id: str, referencia: str, transaccion_id: str) -> dict:
        self.verificar_entorno_pruebas()
        recarga = await self.recarga_repository.get_by_referencia(referencia)
        if not recarga or str(recarga.prestador_id) != prestador_id:
            raise HTTPException(status_code=404, detail="Recarga no encontrada.")
        keys = parse_qs(urlsplit(recarga.checkout_url).query).get("public-key", [])
        if keys != [WOMPI_PUBLIC_KEY]:
            raise HTTPException(status_code=409, detail="La recarga no pertenece al checkout de pruebas actual.")
        if recarga.wompi_transaction_id and recarga.wompi_transaction_id != transaccion_id:
            raise HTTPException(status_code=409, detail="La recarga está asociada a otra transacción.")

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"https://sandbox.wompi.co/v1/transactions/{transaccion_id}",
                    headers={"Authorization": f"Bearer {WOMPI_PRIVATE_KEY}"},
                )
                response.raise_for_status()
                tx = response.json().get("data")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(status_code=404, detail="Transacción de prueba no encontrada en Wompi.")
            raise HTTPException(status_code=502, detail="No pudimos consultar Wompi Sandbox.")
        except (httpx.RequestError, ValueError, AttributeError):
            raise HTTPException(status_code=502, detail="No pudimos consultar Wompi Sandbox.")

        if not isinstance(tx, dict) or tx.get("id") != transaccion_id or tx.get("reference") != referencia:
            raise HTTPException(status_code=409, detail="La transacción no corresponde a esta recarga.")
        result = await self._aplicar_estado_transaccion(
            tx, expected_transaction_id=transaccion_id, expected_provider=prestador_id,
        )
        recarga = result.get("recarga")
        if recarga is None:
            raise HTTPException(status_code=404, detail="Recarga no encontrada.")
        prestador = await self.prestador_repository.get_by_id(prestador_id)
        return self._serialize_recarga(recarga, saldo_disponible=float(prestador.saldo or 0) if prestador else 0)

    @staticmethod
    def _serialize_recarga(recarga, saldo_disponible: Optional[float] = None) -> dict:
        data = {
            "id": str(recarga.id),
            "referencia": recarga.referencia,
            "monto": float(recarga.monto),
            "monto_en_centavos": int(recarga.monto_en_centavos),
            "moneda": recarga.moneda,
            "estado": recarga.estado,
            "saldo_acreditado": bool(recarga.saldo_acreditado),
            "checkout_url": recarga.checkout_url,
            "wompi_transaction_id": recarga.wompi_transaction_id,
            "metodo_pago": recarga.metodo_pago,
            "created_at": recarga.created_at.isoformat() if recarga.created_at else None,
            "confirmed_at": recarga.confirmed_at.isoformat() if recarga.confirmed_at else None,
        }
        if saldo_disponible is not None:
            data["saldo_disponible"] = float(saldo_disponible)
        return data

    @staticmethod
    def _build_integrity_signature(
        referencia: str, amount_in_cents: int, currency: str = "COP"
    ) -> str:
        raw = f"{referencia}{amount_in_cents}{currency}{WOMPI_INTEGRITY_SECRET}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _resolve_property(data: dict, path: str) -> Any:
        current: Any = data
        for part in path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return ""
        return "" if current is None else current

    @classmethod
    def _verify_event_signature(
        cls, payload: dict, header_checksum: Optional[str] = None
    ) -> bool:
        if not WOMPI_EVENTS_SECRET:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="WOMPI_EVENTS_SECRET no está configurado",
            )

        signature = payload.get("signature") or {}
        properties = signature.get("properties") or []
        checksum = (signature.get("checksum") or header_checksum or "").strip().lower()
        timestamp = payload.get("timestamp")
        data = payload.get("data") or {}

        if not properties or not checksum or timestamp is None:
            return False

        values = [str(cls._resolve_property(data, prop)) for prop in properties]
        concat = f"{''.join(values)}{timestamp}{WOMPI_EVENTS_SECRET}"
        expected = hashlib.sha256(concat.encode("utf-8")).hexdigest().lower()
        return hmac.compare_digest(expected, checksum)

    async def iniciar_recarga(
        self,
        prestador_id: str,
        monto: int,
        redirect_url: Optional[str] = None,
    ) -> dict:
        if monto < MIN_RECHARGE_COP:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El monto mínimo de recarga es ${MIN_RECHARGE_COP:,} COP",
            )

        if not WOMPI_PUBLIC_KEY or not WOMPI_INTEGRITY_SECRET:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Las credenciales de Wompi no están configuradas en el servidor",
            )

        prestador = await self.prestador_repository.get_by_id(prestador_id)
        if not prestador:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Prestador no encontrado",
            )

        referencia = f"servia-rec-{uuid.uuid4().hex[:16]}"
        amount_in_cents = int(monto) * 100
        currency = "COP"
        integrity_signature = self._build_integrity_signature(
            referencia, amount_in_cents, currency
        )

        params = {
            "public-key": WOMPI_PUBLIC_KEY,
            "currency": currency,
            "amount-in-cents": str(amount_in_cents),
            "reference": referencia,
            "signature:integrity": integrity_signature,
        }

        final_redirect = (redirect_url or WOMPI_REDIRECT_URL or "").strip()
        # CloudFront de Wompi bloquea con 403 si redirect-url usa http:// o localhost/127.0.0.1
        if (
            final_redirect.startswith("https://")
            and "localhost" not in final_redirect.lower()
            and "127.0.0.1" not in final_redirect
        ):
            params["redirect-url"] = final_redirect

        usuario = getattr(prestador, "usuario", None)
        if usuario:
            if getattr(usuario, "email", None):
                params["customer-data:email"] = usuario.email
            if getattr(usuario, "nombre_completo", None):
                params["customer-data:full-name"] = usuario.nombre_completo
            if getattr(usuario, "telefono", None):
                params["customer-data:phone-number"] = usuario.telefono

        separator = "&" if "?" in WOMPI_CHECKOUT_URL else "?"
        checkout_url = f"{WOMPI_CHECKOUT_URL}{separator}{urlencode(params)}"

        recarga = await self.recarga_repository.create(
            {
                "prestador_id": prestador_id,
                "referencia": referencia,
                "monto": monto,
                "monto_en_centavos": amount_in_cents,
                "moneda": currency,
                "estado": "pendiente",
                "saldo_acreditado": False,
                "checkout_url": checkout_url,
            }
        )

        return self._serialize_recarga(
            recarga, saldo_disponible=float(getattr(prestador, "saldo", 0.0) or 0.0)
        )

    async def _aplicar_estado_transaccion(
        self, tx: dict, raw_event: Optional[dict] = None,
        *, expected_transaction_id: Optional[str] = None, expected_provider: Optional[str] = None,
    ) -> dict:
        referencia = (tx.get("reference") or "").strip()
        if not referencia:
            return {"status": "ignored", "reason": "missing_reference"}

        db = self.recarga_repository.db
        try:
            recarga = await self.recarga_repository.get_by_referencia(
                referencia, for_update=True
            )
            if not recarga:
                await db.rollback()
                return {"status": "ignored", "reason": "reference_not_found"}

            if expected_provider and (
                str(recarga.prestador_id) != expected_provider
                or recarga.wompi_transaction_id not in (None, expected_transaction_id)
            ):
                raise HTTPException(status_code=409, detail="La recarga cambió durante la verificación.")

            amount_in_cents = int(tx.get("amount_in_cents") or 0)
            currency = (tx.get("currency") or "").upper()
            if amount_in_cents != int(recarga.monto_en_centavos) or currency != recarga.moneda:
                await db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="El monto o moneda de la transacción no coincide con la recarga",
                )

            wompi_status = (tx.get("status") or "PENDING").upper()
            nuevo_estado = WOMPI_STATUS_MAP.get(wompi_status, "pendiente")
            tx_id = str(tx.get("id")) if tx.get("id") else recarga.wompi_transaction_id
            metodo = tx.get("payment_method_type") or recarga.metodo_pago

            if recarga.saldo_acreditado:
                recarga.wompi_transaction_id = tx_id
                recarga.metodo_pago = metodo
                if raw_event:
                    recarga.wompi_payload = raw_event
                await db.commit()
                await db.refresh(recarga)
                return {"status": "already_processed", "recarga": recarga}

            recarga.estado = nuevo_estado
            recarga.wompi_transaction_id = tx_id
            recarga.metodo_pago = metodo
            if raw_event:
                recarga.wompi_payload = raw_event

            if nuevo_estado == "aprobada":
                prestador = (
                    await db.execute(
                        select(Prestador)
                        .where(Prestador.id == recarga.prestador_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()

                if not prestador:
                    await db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Prestador no encontrado",
                    )

                saldo_actual = Decimal(str(prestador.saldo or 0))
                monto_recarga = Decimal(str(recarga.monto or 0))
                prestador.saldo = saldo_actual + monto_recarga

                recarga.saldo_acreditado = True
                recarga.confirmed_at = datetime.now(timezone.utc)

                db.add(
                    Notificacion(
                        usuario_id=prestador.id,
                        titulo="Recarga de saldo aprobada",
                        mensaje=f"Se acreditaron ${int(recarga.monto):,} COP a tu saldo disponible.",
                        tipo="recarga_aprobada",
                        referencia_id=recarga.referencia,
                        data={
                            "role": "profesional",
                            "destination": "balance",
                            "referencia": recarga.referencia,
                            "monto": float(recarga.monto),
                        },
                    )
                )

            await db.commit()
            await db.refresh(recarga)
            return {"status": "updated", "recarga": recarga}
        except Exception:
            await db.rollback()
            raise

    async def procesar_webhook(
        self, payload: dict, header_checksum: Optional[str] = None
    ) -> dict:
        if not self._verify_event_signature(payload, header_checksum):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firma de evento Wompi inválida",
            )

        data = payload.get("data") or {}
        tx = data.get("transaction")
        if not isinstance(tx, dict):
            return {"status": "ignored", "reason": "no_transaction_in_event"}

        result = await self._aplicar_estado_transaccion(tx, raw_event=payload)
        recarga = result.get("recarga")
        return {
            "status": result["status"],
            "referencia": recarga.referencia if recarga else tx.get("reference"),
            "estado": recarga.estado if recarga else None,
        }

    async def verificar_recarga(self, prestador_id: str, referencia: str) -> dict:
        recarga = await self.recarga_repository.get_by_referencia(referencia)
        if not recarga or str(recarga.prestador_id) != str(prestador_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recarga no encontrada",
            )

        if recarga.estado == "pendiente" and WOMPI_PRIVATE_KEY:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        f"{WOMPI_API_URL}/transactions",
                        params={"reference": referencia},
                        headers={"Authorization": f"Bearer {WOMPI_PRIVATE_KEY}"},
                    )
                    if response.status_code == 200:
                        body = response.json()
                        txs = body.get("data") or []
                        if isinstance(txs, list) and txs:
                            result = await self._aplicar_estado_transaccion(
                                txs[0], raw_event=body
                            )
                            if result.get("recarga"):
                                recarga = result["recarga"]
            except Exception:
                # Si Wompi no responde en este instante, devolvemos el estado actual en DB.
                pass

        prestador = await self.prestador_repository.get_by_id(prestador_id)
        saldo_disponible = float(getattr(prestador, "saldo", 0.0) or 0.0) if prestador else 0.0
        return self._serialize_recarga(recarga, saldo_disponible=saldo_disponible)

    async def listar_recargas(self, prestador_id: str) -> list[dict]:
        recargas = await self.recarga_repository.list_by_prestador(prestador_id)
        return [self._serialize_recarga(r) for r in recargas]
