"""Fechas y horas legibles en la zona horaria del negocio."""

import os
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VACIO = "—"
ZONA_NOMBRE = os.getenv("ZONA_HORARIA", "America/Panama")
try:
    ZONA = ZoneInfo(ZONA_NOMBRE)
except ZoneInfoNotFoundError:  # despliegues sin base de datos de zonas
    ZONA = timezone.utc

_SOLO_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fecha_hora(valor: object) -> str:
    """Muestra el instante exacto de la acción en hora local de Panamá.

    El backend guarda UTC; convertir acá evita que una revisión hecha a las
    23:50 del 28 aparezca como 04:50 del 29. Las fechas sin hora (la fecha de
    emisión de una factura) se dejan como fecha.
    """
    texto = str(valor or "").strip()
    if not texto:
        return VACIO
    if _SOLO_FECHA.match(texto):
        try:
            return datetime.strptime(texto, "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return texto
    try:
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return texto
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(ZONA).strftime("%d/%m/%Y %H:%M:%S")


__all__ = ["VACIO", "fecha_hora"]
