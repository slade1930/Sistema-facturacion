"""Seguimiento persistente de los reentrenamientos de ML.

La tabla es aditiva: no toca facturas, modelos ni migraciones aplicadas.
Guarda progreso real por etapas y épocas para que la interfaz pueda
consultarlo con un temporizador, incluso si la pestaña se recarga.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ESTADOS_JOB = (
    "pendiente",
    "en curso",
    "completado",
    "completado con respaldo",
    "omitido",
    "error",
)


class TrabajoML(Base):
    __tablename__ = "ml_jobs"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'en curso', 'completado', "
            "'completado con respaldo', 'completado con avisos', "
            "'omitido', 'error')",
            name="ck_ml_jobs_estado",
        ),
        Index("ix_ml_jobs_iniciado_en", "iniciado_en"),
    )

    job_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    estado: Mapped[str] = mapped_column(String(40), nullable=False, default="pendiente")
    modelos: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    pasos: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    progreso: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    etapa: Mapped[str] = mapped_column(String(120), nullable=False, default="En cola")
    detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    resultado: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelado: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    aviso_bloqueo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    iniciado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finalizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
