"""Piezas comunes de las pantallas de aprendizaje automático.

Acá solo se formatea lo que entrega el backend: nunca se calculan puntajes,
periodos ni sugerencias en la interfaz.
"""

import math
import unicodedata
from datetime import datetime, timezone
from typing import Any, Iterable

from nicegui import ui

from components.acetato import grafico, kpi, tabla_datos
from components.dashboard import (
    badge_texto,
    estado_vacio_dashboard,
    kpi as kpi_dashboard,
    tarjeta,
)

VACIO = "—"
SIN_DATOS = "Aún no hay suficientes datos para esta predicción."
SIN_MODELO = "Modelo no entrenado."

ALIAS_PRONOSTICO = (
    "pronostico",
    "proyeccion",
    "forecast",
    "ingresos",
    "ventas",
)
ALIAS_RECOMENDACIONES = (
    "recomendacion",
    "recomendador",
    "productos",
)
ALIAS_ANOMALIAS = (
    "anomalia",
    "deteccionanomalias",
    "outlier",
    "revision",
)
ALIAS_ASISTENTE = (
    "asistente",
    "intencion",
    "consultas",
    "chat",
)


def _normalizar(valor: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or "").lower())
    return "".join(caracter for caracter in texto if not unicodedata.combining(caracter) and caracter.isalnum())


def datos_estado(estado: Any) -> list[dict[str, Any]]:
    """Lista de modelos del estado; nunca devuelve datos inventados."""
    if not isinstance(estado, dict):
        return []
    return [modelo for modelo in (estado.get("modelos") or []) if isinstance(modelo, dict)]


def modelo_para(
    estado: Any, modelo: Any, alias: Iterable[str] = ()
) -> dict[str, Any]:
    """Busca el modelo exacto y, si no está, lo identifica por su etiqueta."""
    modelos = datos_estado(estado)
    if not modelos:
        return {}

    clave = _normalizar(modelo)
    campos = ("clave", "nombre", "etiqueta", "fuente")
    if clave:
        for campo in campos:
            for candidato in modelos:
                if _normalizar(candidato.get(campo)) == clave:
                    return candidato

    normalizados = [_normalizar(item) for item in alias]
    normalizados = [item for item in normalizados if item]
    for apodo in normalizados:
        for candidato in modelos:
            texto = _normalizar(" ".join(str(candidato.get(campo) or "") for campo in campos))
            if apodo in texto:
                return candidato

    if len(modelos) == 1:
        return modelos[0]
    return {}


def fecha_entrenamiento(valor: Any) -> str:
    """Fecha ISO a dd/mm/aaaa HH:MM UTC, sin exponer `None` ni `NaN`."""
    texto = str(valor or "").strip()
    if not texto:
        return "sin fecha de entrenamiento"
    try:
        fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return "sin fecha de entrenamiento"
    if fecha.tzinfo is not None:
        fecha = fecha.astimezone(timezone.utc)
    return fecha.strftime("%d/%m/%Y %H:%M UTC")


def es_numero(valor: Any) -> bool:
    if isinstance(valor, bool) or valor is None:
        return False
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return False
    return math.isfinite(numero)


def numero_seguro(valor: Any, decimales: int = 2) -> str:
    if not es_numero(valor):
        return VACIO
    return f"{float(valor):.{decimales}f}"


def texto_seguro(valor: Any, vacio: str = VACIO) -> str:
    if valor is None:
        return vacio
    texto = str(valor).strip()
    if not texto or texto.lower() in {"none", "nan", "null"}:
        return vacio
    return texto


def limpiar_numero(valor: Any) -> Any:
    """Para tablas y gráficos: un valor inválido se vuelve `None`."""
    return valor if es_numero(valor) else None


def series_de(resultado: Any) -> list[dict[str, Any]]:
    """Periodos y valores válidos del pronóstico, sin cifras inventadas."""
    if not isinstance(resultado, dict):
        return []
    periodos = list(resultado.get("periodos") or [])
    valores = list(resultado.get("valores") or [])
    series: list[dict[str, Any]] = []
    for periodo, valor in zip(periodos, valores):
        if not es_numero(valor):
            continue
        texto_periodo = texto_seguro(periodo, "")
        if not texto_periodo:
            continue
        series.append({"periodo": texto_periodo, "valor": float(valor)})
    return series


def motivo_no_disponible(
    resultado: Any, estado: Any, modelo: Any, alias: Iterable[str] = ()
) -> str:
    """Distingue un modelo sin entrenar de un modelo sin datos suficientes."""
    if isinstance(resultado, dict) and "motivo" in resultado:
        motivo = str(resultado.get("motivo") or "").strip()
        return SIN_MODELO if motivo == "sin modelo" else SIN_DATOS
    informacion = modelo_para(estado, modelo, alias)
    if informacion and informacion.get("entrenado") is False:
        return SIN_MODELO
    return SIN_DATOS


def rotulo_modelo(
    estado: Any,
    modelo: Any,
    alias: Iterable[str] = (),
    *,
    sugerencia: bool = False,
) -> None:
    """Rotulo discreto y obligatorio con fuente y último entrenamiento."""
    informacion = modelo_para(estado, modelo, alias)
    fuente = texto_seguro(informacion.get("fuente"), "no disponible")
    entrenamiento = fecha_entrenamiento(informacion.get("entrenado_en"))
    with ui.element("div").classes("w-full flex flex-wrap gap-2 acetato-ayuda"):
        ui.label(
            f"ⓘ Fuente: {fuente} · Último entrenamiento: {entrenamiento}"
        ).classes("acetato-ayuda")
        if sugerencia:
            ui.label("ⓘ Sugerencia automática").classes("acetato-ayuda")


def sin_evaluar(mensaje: str, *, titulo: str = "Sin predicción") -> None:
    """Estado no disponible o vacío, siempre con una acción concreta."""
    with tarjeta(titulo, "Sugerencia automática", columna=12):
        estado_vacio_dashboard(
            mensaje, "Vuelve a mirar cuando haya más datos.", icono="psychology"
        )


def cargando(contenedor: Any, filas: int = 4) -> None:
    from components.acetato import estado_cargando

    contenedor.clear()
    with contenedor:
        estado_cargando(filas)


def pintar_pronostico(resultado: Any, *, titulo: str = "Pronóstico") -> None:
    """Curva y cifras del pronóstico; solo usa valores válidos del backend."""
    series = series_de(resultado)
    if not series:
        estado_vacio_dashboard(
            "Todavía no hay periodos proyectados.",
            "Prueba con otro horizonte o vuelve a mirar más tarde.",
            icono="show_chart",
        )
        return

    with ui.element("div").classes("db-grilla w-full"):
        kpi_dashboard(
            "Periodos proyectados",
            len(series),
            icono="calendar_month",
            pie="Según el horizonte elegido",
            mostrar_variacion=False,
        )
        kpi_dashboard(
            "Último valor estimado",
            numero_seguro(series[-1]["valor"]),
            icono="trending_up",
            pie="Sugerencia automática",
            mostrar_variacion=False,
        )
    with tarjeta(titulo, "Sugerencia automática", columna=12):
        grafico(
            [{"fecha": punto["periodo"], "total": punto["valor"]} for punto in series],
            titulo=titulo,
        )
        tabla_datos(
                [
                    {
                        "name": "periodo",
                        "label": "Período",
                        "field": "periodo",
                        "align": "left",
                    },
                    {
                        "name": "valor",
                        "label": "Valor estimado",
                        "field": "valor",
                        "align": "right",
                    },
                ],
                [
                    {
                        "periodo": punto["periodo"],
                        "valor": numero_seguro(punto["valor"]),
                    }
                    for punto in series
                ],
                row_key="periodo",
            )


def _resumen_dato(dato: Any) -> str:
    if isinstance(dato, dict):
        partes = [
            texto_seguro(valor)
            for valor in dato.values()
            if not isinstance(valor, (dict, list))
        ]
        texto = " · ".join(parte for parte in partes if parte != VACIO)
        return texto or VACIO
    if isinstance(dato, (list, tuple)):
        return " · ".join(
            texto_seguro(valor)
            for valor in dato
            if not isinstance(valor, (dict, list))
        )
    return texto_seguro(dato)


def pintar_respuesta_asistente(resultado: Any, *, titulo: str = "Respuesta") -> None:
    """Respuesta del asistente sin volcar datos ajenos ni valores inválidos."""
    if not isinstance(resultado, dict):
        estado_vacio_dashboard(
            "Todavía no hay una respuesta para mostrar.",
            "Escribe una pregunta sobre tus pedidos o tus facturas.",
            icono="chat",
        )
        return
    respuesta = texto_seguro(resultado.get("respuesta"), "")
    if not respuesta:
        estado_vacio_dashboard(
            "Todavía no hay una respuesta para mostrar.",
            "Prueba con una pregunta más concreta.",
            icono="chat",
        )
        return

    with tarjeta(titulo, "Sugerencia automática", columna=12):
        ui.label(respuesta).classes("orq-dato-valor acetato-asistente-respuesta w-full")
        intencion = texto_seguro(resultado.get("intencion"), "")
        if intencion:
            ui.label(f"Intención: {intencion}").classes("acetato-ayuda")
            badge_texto(intencion, tono="info", icono="psychology")
        confianza = resultado.get("confianza")
        if es_numero(confianza):
            kpi("Confianza", confianza, decimales=2)

        datos = list(resultado.get("datos") or [])
        resumenes = [_resumen_dato(dato) for dato in datos[:10]]
        resumenes = [resumen for resumen in resumenes if resumen != VACIO]
        if resumenes:
            with ui.column().classes("w-full gap-1 acetato-asistente-datos"):
                for resumen in resumenes:
                    ui.label(resumen).classes("acetato-ayuda")


__all__ = [
    "ALIAS_ANOMALIAS",
    "ALIAS_ASISTENTE",
    "ALIAS_PRONOSTICO",
    "ALIAS_RECOMENDACIONES",
    "SIN_DATOS",
    "SIN_MODELO",
    "VACIO",
    "cargando",
    "datos_estado",
    "es_numero",
    "fecha_entrenamiento",
    "limpiar_numero",
    "modelo_para",
    "motivo_no_disponible",
    "numero_seguro",
    "pintar_pronostico",
    "pintar_respuesta_asistente",
    "rotulo_modelo",
    "series_de",
    "sin_evaluar",
    "texto_seguro",
]
