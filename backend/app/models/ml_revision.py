"""Seguimiento humano de las sugerencias de anomalías.

Solo guarda quién revisó una sugerencia y cuándo. NUNCA guarda ni cambia
el estado contable de la factura: eso sigue siendo `Factura.estado`.
"""

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

BIGINT = BigInteger().with_variant(Integer, "sqlite")


class EstadoRevisionAnomalia(str, Enum):
    PENDIENTE = "pendiente"
    REVISADA_LEGITIMA = "revisada_legitima"
    ESCALADA = "escalada"


def _valores(enum_cls):
    return [miembro.value for miembro in enum_cls]


class RevisionAnomalia(Base):
    __tablename__ = "ml_revision_anomalia"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'revisada_legitima', 'escalada')",
            name="ck_ml_revision_anomalia_estado",
        ),
        Index("ix_ml_revision_anomalia_fecha", "fecha"),
    )

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True)
    factura_id: Mapped[int] = mapped_column(
        BIGINT,
        ForeignKey("factura.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    estado: Mapped[EstadoRevisionAnomalia] = mapped_column(
        SAEnum(
            EstadoRevisionAnomalia,
            name="estado_revision_anomalia",
            values_callable=_valores,
        ),
        nullable=False,
        default=EstadoRevisionAnomalia.PENDIENTE,
        server_default=EstadoRevisionAnomalia.PENDIENTE.value,
    )
    cuenta_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("cuenta.id", ondelete="SET NULL"), nullable=True
    )
    nombre_usuario: Mapped[str | None] = mapped_column(String(80), nullable=True)
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["EstadoRevisionAnomalia", "RevisionAnomalia"]
