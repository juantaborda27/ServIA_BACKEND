from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RecargaWompiCreate(BaseModel):
    monto: int = Field(..., ge=10000, description="Valor de recarga en COP (mínimo 10.000)")
    redirect_url: Optional[str] = None
    solo_pruebas: bool = False


class VerificacionManualWompi(BaseModel):
    transaccion_id: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_-]+$")


class RecargaWompiResponse(BaseModel):
    id: str
    referencia: str
    monto: float
    monto_en_centavos: int
    moneda: str
    estado: str
    saldo_acreditado: bool
    checkout_url: str
    wompi_transaction_id: Optional[str] = None
    metodo_pago: Optional[str] = None
    created_at: datetime
    confirmed_at: Optional[datetime] = None

    class Config:
        from_attributes = True
