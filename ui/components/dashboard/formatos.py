"""Formato local y exportaciones de los dashboards.

Toda cifra que ve el usuario se formatea aquí: miles con punto, decimales con
coma, fecha dd/mm/aaaa y moneda en dólares. El backend sigue entregando los
valores originales; esta capa solo los presenta.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO, StringIO
from typing import Any, Iterable, Mapping, Sequence

from nicegui import ui

VACIO = "—"


def _decimal(valor: Any) -> Decimal | None:
    if valor is None or str(valor).strip() == "":
        return None
    try:
        return Decimal(str(valor).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def numero(valor: Any, decimales: int | None = None) -> str:
    """Número en español: 1.234,50. Respeta los decimales recibidos."""
    dato = _decimal(valor)
    if dato is None:
        return str(valor) if valor not in (None, "") else VACIO
    if decimales is None:
        texto = format(dato, "f")
        decimales = len(texto.split(".", 1)[1]) if "." in texto else 0
    redondeado = dato.quantize(
        Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP
    )
    entero, _, fraccion = format(redondeado, f".{decimales}f").partition(".")
    signo = "-" if entero.startswith("-") else ""
    entero = entero.lstrip("-")
    partes = [entero[max(i - 3, 0) : i] for i in range(len(entero), 0, -3)]
    agrupado = ".".join(reversed(partes))
    if decimales:
        return f"{signo}{agrupado},{fraccion}"
    return f"{signo}{agrupado}"


def moneda(valor: Any) -> str:
    """Importe en dólares con formato local: $ 1.234,50."""
    dato = _decimal(valor)
    if dato is None:
        return str(valor) if valor not in (None, "") else VACIO
    return f"$ {numero(dato, 2)}"


def fecha(valor: Any) -> str:
    """ISO de backend a dd/mm/aaaa, sin cambiar zonas horarias."""
    texto = str(valor or "").strip()
    if not texto:
        return VACIO
    dia = texto[:10]
    partes = dia.split("-")
    if len(partes) == 3 and all(parte.isdigit() for parte in partes):
        anio, mes, dia_mes = partes
        return f"{dia_mes}/{mes}/{anio}"
    return dia


def fecha_hora(valor: Any) -> str:
    """ISO de backend a 'dd/mm/aaaa HH:MM' en hora local de la base."""
    texto = str(valor or "").strip()
    if not texto:
        return VACIO
    dia = fecha(texto[:10])
    hora = texto[11:16] if len(texto) >= 16 and texto[10] in "T " else ""
    return f"{dia} {hora}".strip()


def texto(valor: Any) -> str:
    if valor is None or str(valor).strip() == "":
        return VACIO
    return str(valor)


def variacion(actual: Any, anterior: Any) -> tuple[str, str] | None:
    """Devuelve (etiqueta, clase) o None cuando no hay base de comparación."""
    nuevo, viejo = _decimal(actual), _decimal(anterior)
    if nuevo is None or viejo is None or viejo == 0:
        return None
    pct = (nuevo - viejo) / abs(viejo) * 100
    simbolo = "↑" if pct > 0 else "↓" if pct < 0 else "→"
    clase = "sube" if pct > 0 else "baja" if pct < 0 else "neutro"
    return f"{simbolo} {numero(abs(pct), 1)} %", clase


def _celda(fila: Mapping[str, Any], campo: str) -> str:
    valor = fila.get(campo)
    if isinstance(valor, (int, float, Decimal)):
        return numero(valor, 2 if isinstance(valor, float) else None)
    return texto(valor)


def _preparar(
    filas: Iterable[Mapping[str, Any]], columnas: Sequence[Mapping[str, Any]]
) -> tuple[list[str], list[list[str]]]:
    cabeceras = [str(col.get("label") or col.get("name") or "") for col in columnas]
    cuerpo = [
        [_celda(fila, str(col.get("field") or col.get("name") or "")) for col in columnas]
        for fila in filas
    ]
    return cabeceras, cuerpo


def exportar_csv(
    nombre: str,
    filas: Iterable[Mapping[str, Any]],
    columnas: Sequence[Mapping[str, Any]],
) -> None:
    """Descarga CSV con BOM y ';' para abrirlo directo en Excel en español."""
    import csv

    cabeceras, cuerpo = _preparar(filas, columnas)
    texto = StringIO()
    escritor = csv.writer(texto, delimiter=";", lineterminator="\r\n")
    escritor.writerow(cabeceras)
    escritor.writerows(cuerpo)
    contenido = b"\xef\xbb\xbf" + texto.getvalue().encode("utf-8")
    ui.download(contenido, nombre if nombre.endswith(".csv") else f"{nombre}.csv")


def exportar_pdf(
    nombre: str,
    titulo: str,
    filas: Iterable[Mapping[str, Any]],
    columnas: Sequence[Mapping[str, Any]],
) -> None:
    """Descarga un PDF tabular usando reportlab, ya presente en el backend."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    cabeceras, cuerpo = _preparar(filas, columnas)
    buffer = BytesIO()
    documento = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=titulo,
    )
    estilo = getSampleStyleSheet()["Heading2"]
    ancho = documento.width
    datos = [cabeceras] + cuerpo or [cabeceras]
    tabla = Table(datos, colWidths=[ancho / max(len(cabeceras), 1)] * len(cabeceras), repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312E81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    documento.build([Paragraph(titulo, estilo), Spacer(1, 6 * mm), tabla])
    ui.download(
        buffer.getvalue(), nombre if nombre.endswith(".pdf") else f"{nombre}.pdf"
    )


__all__ = [
    "VACIO",
    "exportar_csv",
    "exportar_pdf",
    "fecha",
    "fecha_hora",
    "moneda",
    "numero",
    "texto",
    "variacion",
]
