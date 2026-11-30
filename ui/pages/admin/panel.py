"""Panel global de métricas del administrador; etapa C2.

Rediseñado con el sistema de diseño de dashboards: grilla responsive, KPIs con
variación, gráficas ECharts con tema unificado y tablas exportables. Los datos
siguen viniendo de los mismos endpoints reales; acá solo se presentan.
"""

import asyncio
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

from nicegui import app, ui

from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    rango_periodo,
)
from components.dashboard import (
    area_pronostico,
    badge_estado,
    botones_exportar,
    columna,
    dashboard,
    donas,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    heatmap,
    horizontales,
    kpi,
    tabla_dashboard,
    tarjeta,
)
from components.dashboard import formatos
from components.dashboard.kpis import actualizar_valor_kpi
from components.forms import mostrar_error, selector_orquidea
from state.cliente_api import ErrorApi

PERIODOS = {
    "todo": "Todo el tiempo",
    "30": "Últimos 30 días",
    "90": "Últimos 90 días",
    "anio": "Este año",
}

COLUMNAS_RANKING = (
    columna("nombre", "Producto"),
    columna("sku", "SKU"),
    columna("unidades", "Unidades", tipo="numero", alineacion="right"),
    columna("monto", "Monto", tipo="moneda", alineacion="right"),
    columna("pedidos", "Pedidos", tipo="numero", alineacion="right"),
)
COLUMNAS_ANOMALIAS = (
    columna("numero_serie", "Factura"),
    columna("cliente_nombre", "Cliente"),
    columna("total", "Total", tipo="moneda", alineacion="right"),
    columna("puntaje_anomalia", "Puntaje", tipo="numero", alineacion="right"),
    columna("motivo_anomalia", "Motivo"),
    columna("estado_contable", "Estado contable"),
)


def consultar_resumen(api: Any, parametros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/panel/resumen", params=parametros)


def consultar_ingresos(api: Any, parametros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/panel/ingresos", params=parametros)


def consultar_productos(api: Any, parametros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/panel/productos", params=parametros)


def consultar_pronostico(api: Any, parametros: dict[str, Any]) -> dict[str, Any]:
    """El panel llama directamente al endpoint de ML; no recalcula nada."""
    return api.get("/api/v1/ml/pronostico", params=parametros)


def listar_sugerencias(api: Any, limite: int = 5) -> list[dict[str, Any]]:
    """La bandeja real de ML: facturas con sugerencia de revisión pendiente."""
    respuesta = api.get(
        "/api/v1/admin/ml/anomalias",
        params={"limite": limite, "solo_sugerencias": "true"},
    )
    if isinstance(respuesta, dict):
        return list(respuesta.get("items") or [])
    return list(respuesta or [])


# La bandeja escribe esta misma clave al guardar una revisión. `app.storage.user`
# se comparte entre pestañas del mismo usuario; el sondeo al endpoint real cubre
# también cambios hechos en otra sesión. Si la API de pruebas no ofrece la ruta,
# el sondeo pasa desapercibido: conserva la última cifra conocida y sigue esperando.
CLAVE_PENDIENTES = "db_anomalias_pendientes"
INTERVALO_SONDEO = 1.0


def contar_pendientes(api: Any) -> int | None:
    """Lee el `total` de pendientes del endpoint permitido, sin inventarlo."""
    try:
        respuesta = api.get(
            "/api/v1/admin/ml/anomalias",
            params={
                "limite": 1,
                "solo_sugerencias": "true",
                "estado_revision": "pendiente",
            },
        )
    except Exception:
        return None
    if not isinstance(respuesta, dict):
        return None
    try:
        return max(0, int(float(respuesta.get("total"))))
    except (TypeError, ValueError, OverflowError):
        return None


def leer_pendientes() -> int | None:
    try:
        valor = app.storage.user.get(CLAVE_PENDIENTES)
    except Exception:
        return None
    try:
        return max(0, int(float(valor)))
    except (TypeError, ValueError, OverflowError):
        return None


def guardar_pendientes(total: Any) -> None:
    try:
        app.storage.user[CLAVE_PENDIENTES] = max(0, int(float(total)))
    except Exception:
        pass


def _parametros(clave_periodo: str) -> dict[str, Any]:
    desde, hasta = rango_periodo(clave_periodo)
    parametros: dict[str, Any] = {}
    if desde is not None:
        parametros["desde"] = desde.isoformat()
    if hasta is not None:
        parametros["hasta"] = hasta.isoformat()
    return parametros


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def _mes(valor: Any) -> str:
    texto = str(valor or "")[:7]
    return texto if len(texto) == 7 and texto[4] == "-" else ""


def actividad_por_estado(facturas: list[dict[str, Any]]) -> tuple[list[str], list[str], list[list[int]]]:
    """Mapa de calor real: meses × estado contable, sobre el historial."""
    conteo: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    estados: list[str] = []
    for factura in facturas:
        mes, estado = _mes(factura.get("fecha")), str(factura.get("estado") or "sin estado")
        if not mes:
            continue
        if estado not in estados:
            estados.append(estado)
        conteo[mes][estado] += 1
    meses = sorted(conteo)
    if not meses:
        return [], [], []
    return meses, estados[:6], [[conteo[mes].get(estado, 0) for estado in estados[:6]] for mes in meses]


def filas_anomalias(sugerencias: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas = []
    for sugerencia in sugerencias:
        revision = sugerencia.get("revision") or {}
        filas.append(
            {
                "numero_serie": formatos.texto(sugerencia.get("numero_serie")),
                "cliente_nombre": formatos.texto(sugerencia.get("cliente_nombre")),
                "total": float(_decimal(sugerencia.get("total"))),
                "puntaje_anomalia": float(_decimal(sugerencia.get("puntaje_anomalia"))),
                "motivo_anomalia": formatos.texto(sugerencia.get("motivo_anomalia")),
                "estado_contable": formatos.texto(sugerencia.get("estado_contable")),
                "revision_estado": formatos.texto(
                    revision.get("estado") if isinstance(revision, dict) else None
                ),
                "revisado_por": formatos.texto(
                    revision.get("nombre_usuario") if isinstance(revision, dict) else None
                ),
                "revisado_en": formatos.fecha_hora(
                    revision.get("fecha") if isinstance(revision, dict) else None
                ),
            }
        )
    return filas


async def _construir_panel() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return

    mensajes = ui.column().classes("w-full")
    api = cliente_admin()
    cliente_ui = ui.context.client
    datos: dict[str, Any] = {}
    periodo_actual = {"clave": "todo"}
    vista: dict[str, Any] = {"valor_anomalias": None}

    with dashboard(
        "Panel de control",
        ruta_activa="/admin/panel",
        subtitulo="Vista global de facturación, empresas y sugerencias del modelo.",
        migas=(("Administración", "/admin/panel"), ("Panel", None)),
        rol="admin",
        acciones=lambda: ui.link(
            "Ver bandeja completa", "/admin/ml/anomalias"
        ).classes("orq-boton orq-boton--texto"),
    ):
        selector = selector_orquidea(
            "Período", PERIODOS, value="todo", buscar=False
        ).classes("w-48")

        cifras_zone = ui.element("div").classes("db-grilla w-full")
        tendencia_zone = ui.element("div").classes("db-grilla w-full")
        distribucion_zone = ui.element("div").classes("db-grilla w-full")
        ranking_zone = ui.element("div").classes("db-grilla w-full")
        anomalias_zone = ui.element("div").classes("w-full")
        for zona in (
            cifras_zone,
            tendencia_zone,
            distribucion_zone,
            ranking_zone,
            anomalias_zone,
        ):
            with zona:
                esqueleto_dashboard(3 if zona is cifras_zone else 1)

        async def cargar() -> None:
            parametros = _parametros(periodo_actual["clave"])
            mensajes.clear()
            try:
                resumen, ingresos, productos, pronostico, sugerencias = await asyncio.gather(
                    asyncio.to_thread(consultar_resumen, api, parametros),
                    asyncio.to_thread(consultar_ingresos, api, parametros),
                    asyncio.to_thread(consultar_productos, api, parametros),
                    asyncio.to_thread(consultar_pronostico, api, {"meses": 6}),
                    asyncio.to_thread(listar_sugerencias, api),
                )
            except ErrorApi as error:
                with cifras_zone:
                    estado_vacio_dashboard("No pudimos cargar el panel.")
                mostrar_error(mensajes, error)
                return
            except Exception:
                with cifras_zone:
                    estado_vacio_dashboard(
                        "No pudimos cargar el panel. Inténtalo de nuevo."
                    )
                return

            datos["resumen"] = resumen if isinstance(resumen, dict) else {}
            datos["ingresos"] = ingresos if isinstance(ingresos, dict) else {}
            datos["productos"] = productos if isinstance(productos, dict) else {}
            datos["pronostico"] = pronostico if isinstance(pronostico, dict) else {}
            datos["sugerencias"] = sugerencias or []
            datos["pendientes"] = contar_pendientes(api)
            if datos["pendientes"] is not None:
                guardar_pendientes(datos["pendientes"])

            # Consultas auxiliares opcionales: si el backend no las expone, se
            # muestra el estado vacío en lugar de inventar cifras.
            try:
                historial = await asyncio.to_thread(
                    api.get, "/api/v1/historial", params={"limite": 100}
                )
                datos["facturas"] = (
                    list(historial.get("items") or [])
                    if isinstance(historial, dict)
                    else list(historial or [])
                )
            except Exception:
                datos["facturas"] = []
            try:
                anuladas = await asyncio.to_thread(
                    api.post,
                    "/api/v1/ml/asistente/consultar-guiada",
                    json={"intencion": "facturas_anuladas", "parametros": {}},
                )
                datos["anuladas"] = (
                    (anuladas or {}).get("resultado", {}).get("cantidad")
                    if isinstance(anuladas, dict)
                    else None
                )
            except Exception:
                datos["anuladas"] = None

            pintar()

        def pintar() -> None:
            resumen = datos["resumen"]
            ingresos = datos["ingresos"]
            productos = datos["productos"]
            pronostico = datos["pronostico"]
            sugerencias = datos["sugerencias"]
            facturas_periodo = int(resumen.get("facturas_periodo") or 0)
            ingresos_periodo = _decimal(resumen.get("ingresos_periodo"))
            ticket = (
                ingresos_periodo / facturas_periodo if facturas_periodo else Decimal("0")
            )
            evaluado = bool(pronostico.get("evaluado"))
            pendientes = datos.get("pendientes")
            if pendientes is None:
                pendientes = leer_pendientes()
            numero_anomalias = (
                pendientes
                if pendientes is not None
                else int(resumen.get("facturas_en_revision") or 0)
            )

            cifras_zone.clear()
            with cifras_zone:
                kpi(
                    "Facturación",
                    formatos.moneda(ingresos_periodo),
                    icono="payments",
                    pie="Ingresos del periodo",
                )
                kpi(
                    "Facturas del periodo",
                    facturas_periodo,
                    icono="receipt_long",
                    pie="Documentos emitidos",
                )
                kpi(
                    "Empresas activas",
                    int(resumen.get("empresas_activas") or 0),
                    icono="business",
                    pie=f"De {int(resumen.get('empresas_total') or 0)} registradas",
                )
                valor_anomalias = kpi(
                    "Anomalías",
                    numero_anomalias,
                    icono="report_problem",
                    pie="Sugerencias de revisión",
                )
                valor_anomalias.mark("kpi-anomalias-valor")
                vista["valor_anomalias"] = valor_anomalias
                kpi(
                    "Ticket promedio",
                    formatos.moneda(ticket),
                    icono="analytics",
                    pie="Facturación por factura",
                )
                kpi(
                    "Anuladas",
                    formatos.numero(datos.get("anuladas"), 0)
                    if datos.get("anuladas") is not None
                    else "—",
                    icono="cancel",
                    pie="Según el asistente",
                    mostrar_variacion=False,
                )
                ui.label(
                    f"Datos del {formatos.fecha(resumen.get('desde'))} "
                    f"al {formatos.fecha(resumen.get('hasta'))}"
                ).classes("db-card__subtitulo db-col-12")

            tendencia_zone.clear()
            meses = list(ingresos.get("por_mes") or [])
            with tendencia_zone, tarjeta(
                "Ingresos por mes",
                "Facturación real y proyección del modelo.",
                columna=8,
                acciones=lambda: badge_estado(
                    "activo" if evaluado else "pendiente",
                    texto="Proyección: evaluada" if evaluado else "Proyección: sin evaluar",
                ),
            ):
                if meses:
                    area_pronostico(
                        [item.get("mes") for item in meses],
                        [item.get("ingresos") for item in meses],
                        pronostico,
                        etiqueta="Ingresos",
                    )
                else:
                    estado_vacio_dashboard(
                        "Todavía no hay ingresos en este periodo.",
                        "Las facturas emitidas alimentarán esta gráfica.",
                        icono="monitoring",
                    )
            with tendencia_zone, tarjeta("Top empresas", columna=4):
                filas_empresas = [
                    {"nombre": item.get("nombre") or "Sin nombre", "valor": item.get("ingresos")}
                    for item in (ingresos.get("por_empresa") or [])[:6]
                ]
                horizontales(filas_empresas, etiqueta="Ingresos", altura=300)

            distribucion_zone.clear()
            with distribucion_zone, tarjeta("Ingresos por sector", columna=4):
                donas(
                    [
                        {"nombre": item.get("nombre") or "Sin sector", "valor": item.get("ingresos")}
                        for item in (ingresos.get("por_sector") or [])[:8]
                    ]
                )
            with distribucion_zone, tarjeta("Ingresos por categoría", columna=4):
                donas(
                    [
                        {"nombre": item.get("nombre") or "Sin categoría", "valor": item.get("ingresos")}
                        for item in (ingresos.get("por_categoria") or [])[:8]
                    ]
                )
            with distribucion_zone, tarjeta("Actividad por estado", columna=4):
                etiquetas, estados, valores = actividad_por_estado(datos.get("facturas") or [])
                if etiquetas:
                    heatmap(estados, etiquetas, [list(col) for col in zip(*valores)], altura=300)
                else:
                    estado_vacio_dashboard(
                        "No hay historial para el mapa de calor.",
                        "El detalle de facturas aparecerá cuando haya emisiones.",
                        icono="calendar_month",
                    )

            ranking_zone.clear()
            for titulo, clave in (
                ("Más pedidos por unidades", "mas_pedidos_por_unidades"),
                ("Más pedidos por monto", "mas_pedidos_por_monto"),
                ("Menos pedidos", "menos_pedidos"),
            ):
                filas = list(productos.get(clave) or [])
                with ranking_zone, tarjeta(
                    titulo,
                    columna=4,
                    acciones=lambda filas=filas: botones_exportar(
                        titulo.lower().replace(" ", "_"), filas, COLUMNAS_RANKING, pdf=False
                    ),
                ):
                    tabla_dashboard(
                        filas,
                        COLUMNAS_RANKING,
                        row_key="producto_id",
                        pagination=5,
                    )

            anomalias_zone.clear()
            with anomalias_zone, tarjeta(
                "Anomalías sugeridas por el modelo",
                "El equipo revisa cada sugerencia; no se cambia el estado contable.",
                columna=12,
                acciones=lambda: ui.link("Ver bandeja completa", "/admin/ml/anomalias").classes(
                    "orq-boton orq-boton--texto"
                ),
            ):
                if not sugerencias:
                    estado_vacio_dashboard("No hay sugerencias pendientes del modelo.")
                else:
                    for sugerencia in sugerencias:
                        revision = sugerencia.get("revision") or {}
                        cuando = (
                            f" · Revisado: {formatos.fecha_hora(revision.get('fecha'))} "
                            f"por {formatos.texto(revision.get('nombre_usuario'))}"
                            if isinstance(revision, dict) and revision.get("estado")
                            else ""
                        )
                        with ui.element("article").classes("db-notificacion w-full"):
                            with ui.column().classes("gap-0 w-full"):
                                ui.label(
                                    f"{formatos.texto(sugerencia.get('numero_serie'))} · "
                                    f"{formatos.texto(sugerencia.get('cliente_nombre'))} · "
                                    f"{formatos.moneda(sugerencia.get('total'))}"
                                ).classes("font-semibold")
                                ui.label(
                                    "Puntaje: "
                                    f"{formatos.numero(sugerencia.get('puntaje_anomalia'), 0)} / 100"
                                ).classes("db-card__subtitulo")
                                ui.label(
                                    f"Motivo: {formatos.texto(sugerencia.get('motivo_anomalia'))}"
                                ).classes("db-card__subtitulo")
                                ui.label(
                                    f"Estado contable: {formatos.texto(sugerencia.get('estado_contable'))}"
                                    + cuando
                                ).classes("db-card__subtitulo")
                    ui.link("Ver bandeja completa", "/admin/ml/anomalias").classes(
                        "orq-boton orq-boton--texto"
                    )

        async def sondear_anomalias() -> None:
            """Refresca solo la cifra: la revisión puede venir de otra pestaña."""
            total = await asyncio.to_thread(contar_pendientes, api)
            if total is None:
                total = leer_pendientes()
            if total is None:
                return
            with cliente_ui:
                etiqueta = vista.get("valor_anomalias")
                if etiqueta is None or etiqueta.is_deleted:
                    return
                actualizar_valor_kpi(etiqueta, total)
                datos["pendientes"] = total
                guardar_pendientes(total)

        def cambiar_periodo(evento: Any) -> None:
            periodo_actual["clave"] = str(evento.value or "todo")
            asyncio.create_task(cargar())

        selector.on_value_change(cambiar_periodo)
        asyncio.create_task(cargar())
        ui.timer(INTERVALO_SONDEO, sondear_anomalias)


@ui.page("/admin/panel")
async def pagina_panel() -> None:
    await _construir_panel()


@ui.page("/admin")
async def pagina_admin() -> None:
    await _construir_panel()


__all__ = [
    "CLAVE_PENDIENTES",
    "consultar_ingresos",
    "consultar_productos",
    "consultar_pronostico",
    "consultar_resumen",
    "contar_pendientes",
    "guardar_pendientes",
    "leer_pendientes",
    "listar_sugerencias",
    "pagina_admin",
    "pagina_panel",
]
