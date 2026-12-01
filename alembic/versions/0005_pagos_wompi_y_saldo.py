"""pagos Wompi, saldo y comisiones

Revision ID: 0005_pagos_wompi
Revises: 0004_imagenes_publicacion
Create Date: 2026-12-01
"""

from alembic import op


revision = "0005_pagos_wompi"
down_revision = "0004_imagenes_publicacion"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE prestadores ADD COLUMN IF NOT EXISTS "
        "saldo NUMERIC(12, 2) NOT NULL DEFAULT 0.0"
    )
    op.execute(
        "ALTER TABLE postulaciones ADD COLUMN IF NOT EXISTS "
        "comision_retenida NUMERIC(12, 2) NOT NULL DEFAULT 0.00"
    )
    op.execute(
        "ALTER TABLE postulaciones ADD COLUMN IF NOT EXISTS "
        "comision_estado VARCHAR(20) NOT NULL DEFAULT 'sin_cargo'"
    )
    op.execute("""
        CREATE TABLE IF NOT EXISTS recargas_saldo (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            prestador_id UUID NOT NULL REFERENCES prestadores(id) ON DELETE CASCADE,
            referencia VARCHAR(120) NOT NULL UNIQUE,
            monto NUMERIC(12, 2) NOT NULL,
            monto_en_centavos BIGINT NOT NULL,
            moneda VARCHAR(10) NOT NULL DEFAULT 'COP',
            estado VARCHAR(30) NOT NULL DEFAULT 'pendiente',
            saldo_acreditado BOOLEAN NOT NULL DEFAULT FALSE,
            wompi_transaction_id VARCHAR(120),
            metodo_pago VARCHAR(60),
            checkout_url TEXT NOT NULL,
            wompi_payload JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            confirmed_at TIMESTAMPTZ
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_recargas_saldo_prestador_id "
        "ON recargas_saldo(prestador_id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_recargas_saldo_referencia "
        "ON recargas_saldo(referencia)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_recargas_saldo_referencia")
    op.execute("DROP INDEX IF EXISTS ix_recargas_saldo_prestador_id")
    op.execute("DROP TABLE IF EXISTS recargas_saldo")
    op.execute("ALTER TABLE postulaciones DROP COLUMN IF EXISTS comision_estado")
    op.execute("ALTER TABLE postulaciones DROP COLUMN IF EXISTS comision_retenida")
    op.execute("ALTER TABLE prestadores DROP COLUMN IF EXISTS saldo")
