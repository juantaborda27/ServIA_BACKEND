import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class RecargaSaldo(Base):
    __tablename__ = "recargas_saldo"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    prestador_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("prestadores.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    referencia: Mapped[str] = mapped_column(
        String(120),
        unique=True,
        nullable=False,
        index=True,
    )
    monto: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    monto_en_centavos: Mapped[int] = mapped_column(BigInteger, nullable=False)
    moneda: Mapped[str] = mapped_column(String(10), nullable=False, server_default="COP")
    estado: Mapped[str] = mapped_column(String(30), nullable=False, server_default="pendiente")
    saldo_acreditado: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    wompi_transaction_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metodo_pago: Mapped[str | None] = mapped_column(String(60), nullable=True)
    checkout_url: Mapped[str] = mapped_column(Text, nullable=False)
    wompi_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    prestador: Mapped["Prestador"] = relationship()
