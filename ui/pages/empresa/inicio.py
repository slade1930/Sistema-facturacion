"""Panel de compras y recomendaciones de la empresa (etapa B).

Rediseñado con el sistema de diseño de dashboards: solo datos reales del
backend, estados vacíos explicativos y formatos locales en español.
"""

import asyncio
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from nicegui import ui

from components.dashboard import (
    area_pronostico,
    badge_estado,
    botones_exportar,
    columna,
    dashboard,
    donas,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    kpi,
    tabla_dashboard,
    tarjeta,
)
from components.dashboard import formatos
from components.dashboard.recomendaciones import recomendaciones
from components.forms import mostrar_error
from pages.catalogo.catalogo import agregar_al_carrito
from state import auth
from state.cliente_api import ErrorApi
from state.sesion import actualizar_contador, sesion

PLAZOS = (("3", "3 meses"), ("6", "6 meses"), ("12", "12 meses"))
MESES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
COLUMNAS_PEDIDOS = (
    columna("pedido", "Pedido"),
    columna("fecha", "Fecha", tipo="fecha"),
    columna("estado", "Estado"),
    columna("total", "Total", tipo="moneda", alineacion="right"),
)
COLUMNAS_TOP = (
    columna("nombre", "Producto"),
    columna("unidades", "Unidades", tipo="numero", alineacion="right"),
    columna("importe", "Importe", tipo="moneda", alineacion="right"),
)


def leer_items(respuesta: Any) -> list[dict[str, Any]]:
    if isinstance(respuesta, dict):
        return list(respuesta.get("items") or [])
    if isinstance(respuesta, list):
        return list(respuesta)
    return []


def en_plazo(factura: dict[str, Any], dias: int) -> bool:
    """Filtra por fecha sin pedir otro endpoint ni cambiar el formato."""
    texto = str(factura.get("fecha") or "")[:10]
    try:
        fecha = date.fromisoformat(texto)
    except (TypeError, ValueError):
        return True
    return fecha >= date.today() - timedelta(days=dias)


def id_empresa() -> int | None:
    """Id de la empresa en sesión; el backend valida que sea la misma."""
    empresa = (auth.datos_usuario() or {}).get("empresa") or {}
    valor = empresa.get("id") or empresa.get("cliente_id")
    try:
        return int(valor) if valor is not None else None
    except (TypeError, ValueError):
        return None


def ids_carrito() -> list[int]:
    """Los productos ya elegidos no se vuelven a recomendar."""
    try:
        carrito = list(sesion.carrito)
    except Exception:
        return []
    return [
        int(item["producto_id"])
        for item in carrito
        if str(item.get("producto_id") or "").isdigit()
    ]


def ruta_recomendaciones() -> tuple[str, dict[str, Any]]:
    empresa_id = id_empresa()
    if empresa_id is None:
        return "/api/v1/ml/recomendaciones", {"n": 5}
    return (
        f"/api/v1/empresas/{empresa_id}/recomendaciones",
        {"n": 5, "producto_ids": ",".join(str(pid) for pid in ids_carrito())},
    )


def agregar_recomendado(
    producto: dict[str, Any], cantidad: float, envase: str
) -> None:
    agregar_al_carrito(sesion.carrito, producto, envase, float(cantidad))
    actualizar_contador(sesion.carrito)
    ui.notify("Añadido al pedido.")


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def _mes(valor: Any) -> str:
    texto = str(valor or "")[:7]
    return texto if len(texto) == 7 and texto[4] == "-" else ""


def _etiqueta_mes(mes: str) -> str:
    try:
        return f"{MESES[int(mes[5:7]) - 1]} {mes[:4]}"
    except (ValueError, IndexError):
        return mes


def gasto_mensual(facturas: list[dict[str, Any]], meses: int) -> tuple[list[str], list[float]]:
    """Serie mensual calculada sobre las facturas que entregó el backend."""
    por_mes: dict[str, Decimal] = defaultdict(Decimal)
    for factura in facturas:
        mes = _mes(factura.get("fecha"))
        if mes:
            por_mes[mes] += _decimal(factura.get("total"))
    claves = sorted(por_mes)[-meses:]
    return [_etiqueta_mes(mes) for mes in claves], [float(por_mes[mes]) for mes in claves]


def resumen_cifras(
    facturas: list[dict[str, Any]], pedidos: list[dict[str, Any]]
) -> dict[str, Any]:
    hoy = date.today()
    actual, anterior = hoy.strftime("%Y-%m"), (hoy.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    gasto_actual = sum(
        (_decimal(f.get("total")) for f in facturas if _mes(f.get("fecha")) == actual),
        Decimal("0"),
    )
    gasto_anterior = sum(
        (_decimal(f.get("total")) for f in facturas if _mes(f.get("fecha")) == anterior),
        Decimal("0"),
    )
    activos = sum(
        1 for p in pedidos if str(p.get("estado") or "") in {"pendiente", "en_proceso"}
    )
    pendientes = sum(
        1
        for f in facturas
        if str(f.get("estado") or "").lower() in {"pendiente", "en_revision"}
    )
    return {
        "gasto_actual": gasto_actual,
        "gasto_anterior": gasto_anterior,
        "activos": activos,
        "pendientes": pendientes,
        "total": sum((_decimal(f.get("total")) for f in facturas), Decimal("0")),
    }


def compras_por_categoria(
    pedidos: list[dict[str, Any]],
    productos: list[dict[str, Any]],
    categorias: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    nombres_categoria = {
        int(c.get("id")): str(c.get("nombre") or "Sin categoría")
        for c in categorias
        if str(c.get("id") or "").isdigit()
    }
    categoria_producto = {
        int(p.get("id")): int(p.get("categoria_id") or 0)
        for p in productos
        if str(p.get("id") or "").isdigit()
    }
    por_categoria: dict[str, Decimal] = defaultdict(Decimal)
    for pedido in pedidos:
        for linea in pedido.get("lineas") or []:
            try:
                producto_id = int(linea.get("producto_id") or 0)
            except (TypeError, ValueError):
                continue
            categoria = categoria_producto.get(producto_id, 0)
            nombre = nombres_categoria.get(categoria, "Sin categoría")
            por_categoria[nombre] += _decimal(linea.get("subtotal"))
    return [
        {"nombre": nombre, "valor": float(valor)}
        for nombre, valor in sorted(por_categoria.items(), key=lambda item: -item[1])[:8]
    ]


def top_productos(
    pedidos: list[dict[str, Any]], nombres: dict[int, str]
) -> list[dict[str, Any]]:
    unidades: dict[int, Decimal] = defaultdict(Decimal)
    importes: dict[int, Decimal] = defaultdict(Decimal)
    for pedido in pedidos:
        for linea in pedido.get("lineas") or []:
            try:
                producto_id = int(linea.get("producto_id") or 0)
            except (TypeError, ValueError):
                continue
            unidades[producto_id] += _decimal(linea.get("cantidad"))
            importes[producto_id] += _decimal(linea.get("subtotal"))
    return [
        {
            "nombre": nombres.get(pid, f"Producto #{pid}"),
            "unidades": int(unidades[pid]),
            "importe": float(importes[pid]),
        }
        for pid in sorted(unidades, key=lambda clave: -unidades[clave])[:5]
    ]


def filas_pedidos(
    pedidos: list[dict[str, Any]], nombres: dict[int, str]
) -> list[dict[str, Any]]:
    filas = []
    for pedido in pedidos[:8]:
        lineas = pedido.get("lineas") or []
        descripcion = ", ".join(
            f"{linea.get('cantidad')} × {nombres.get(int(linea.get('producto_id') or 0), 'Producto')}"
            for linea in lineas[:2]
        )
        filas.append(
            {
                "pedido": f"Pedido #{pedido.get('id')} · {descripcion}".strip(" ·"),
                "fecha": str(pedido.get("fecha_creacion") or "")[:10],
                "estado": str(pedido.get("estado") or "—"),
                "total": float(_decimal(pedido.get("total_estimado"))),
                "id": pedido.get("id"),
                "factura_id": pedido.get("factura_generada_id"),
            }
        )
    return filas


def descargar_pdf(api: Any, pedido: dict[str, Any]) -> None:
    """Descarga la factura del pedido, sin inventar documentos."""
    factura_id = pedido.get("factura_id")
    if not factura_id:
        ui.notify("Este pedido todavía no tiene factura.", type="info")
        return
    try:
        contenido = api.get(f"/api/v1/facturas/{factura_id}/pdf")
    except ErrorApi:
        ui.notify(
            "No se pudo descargar el PDF. Inténtalo de nuevo.", type="negative"
        )
        return
    if isinstance(contenido, (bytes, bytearray)):
        ui.download(bytes(contenido), f"factura-{factura_id}.pdf")
    else:
        ui.notify("No se pudo descargar el PDF.", type="warning")


@ui.page("/portal/inicio")
async def pagina_inicio() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    nombre = auth.nombre_empresa()
    api = auth.cliente_portal()
    datos: dict[str, Any] = {
        "facturas": [],
        "pedidos": [],
        "productos": [],
        "categorias": [],
        "sugerencias": {},
        "pronostico": {},
    }
    periodo = {"meses": "6"}
    avisos: list[dict[str, Any]] = []

    def notificaciones() -> list[dict[str, Any]]:
        return avisos

    with dashboard(
        f"Hola, {nombre}" if nombre else "Mi portal",
        ruta_activa="/portal/inicio",
        subtitulo="Tus compras, facturas y recomendaciones en un solo lugar.",
        migas=(("Portal", "/portal/inicio"), ("Inicio", None)),
        avisos=notificaciones,
        acciones=lambda: ui.button(
            "Ir al asistente", icon="chat", on_click=lambda: ui.navigate.to("/portal/asistente")
        ).props("flat dense"),
    ):
        mensajes = ui.column().classes("w-full")
        selector = ui.select(
            {clave: etiqueta for clave, etiqueta in PLAZOS},
            value=periodo["meses"],
            label="Periodo del pronóstico",
        ).classes("w-48")

        cifras_zone = ui.element("div").classes("db-grilla w-full")
        gasto_zone = ui.element("div").classes("w-full")
        distribucion_zone = ui.element("div").classes("db-grilla w-full")
        detalle_zone = ui.element("div").classes("db-grilla w-full")
        facturas_zone = ui.element("div").classes("w-full")
        sugerencias_zone = ui.element("div").classes("w-full")
        for zona in (
            cifras_zone,
            gasto_zone,
            distribucion_zone,
            detalle_zone,
            facturas_zone,
            sugerencias_zone,
        ):
            with zona:
                esqueleto_dashboard(3 if zona is cifras_zone else 1)

        async def cargar_pronostico() -> None:
            try:
                respuesta = await asyncio.to_thread(
                    api.get,
                    "/api/v1/portal/ml/pronostico",
                    params={"meses": int(periodo["meses"])},
                )
                datos["pronostico"] = respuesta if isinstance(respuesta, dict) else {}
            except Exception:
                datos["pronostico"] = {}

        async def pintar() -> None:
            facturas, pedidos = datos["facturas"], datos["pedidos"]
            nombres = datos["nombres"]
            cifras = resumen_cifras(facturas, pedidos)
            avisos.clear()
            if cifras["pendientes"]:
                avisos.append(
                    {
                        "titulo": f"{cifras['pendientes']} facturas pendientes",
                        "detalle": "Revisa las facturas en revisión de tu empresa.",
                        "ruta": "/portal/facturas",
                    }
                )
            if cifras["activos"]:
                avisos.append(
                    {
                        "titulo": f"{cifras['activos']} pedidos activos",
                        "detalle": "Hay pedidos pendientes o en proceso.",
                        "ruta": "/portal/pedidos",
                    }
                )

            cifras_zone.clear()
            with cifras_zone:
                kpi("Gasto del mes", float(cifras["gasto_actual"]), anterior=float(cifras["gasto_anterior"]), icono="payments", pie="Comparado con el mes anterior", serie=[float(cifras["gasto_anterior"]), float(cifras["gasto_actual"])], formato="moneda")
                kpi("Pedidos activos", cifras["activos"], icono="local_shipping", pie="Pendientes o en proceso")
                kpi("Facturas pendientes", cifras["pendientes"], icono="fact_check", pie="En revisión")
                kpi("Total facturado", float(cifras["total"]), icono="receipt_long", pie="Historial disponible", formato="moneda")

            gasto_zone.clear()
            periodos, valores = gasto_mensual(facturas, int(periodo["meses"]))
            with gasto_zone, tarjeta(
                "Gasto mensual",
                "Serie real y proyección del modelo cuando está evaluado.",
                columna=8,
                acciones=lambda: badge_estado("activo" if (datos["pronostico"] or {}).get("evaluado") else "pendiente", texto="Pronóstico: evaluado" if (datos["pronostico"] or {}).get("evaluado") else "Proyección: sin evaluar"),
            ):
                if periodos:
                    area_pronostico(periodos, valores, datos["pronostico"], titulo="Gasto real y proyectado", etiqueta="Gasto real")
                else:
                    estado_vacio_dashboard("Todavía no hay gastos mensuales.", "Las facturas que emitas aparecerán aquí.", icono="monitoring")
            with gasto_zone, tarjeta("Distribución por categoría", columna=4):
                donas(compras_por_categoria(pedidos, datos["productos"], datos["categorias"]))

            distribucion_zone.clear()
            with distribucion_zone, tarjeta("Lo que más pides", columna=6):
                filas_top = top_productos(pedidos, nombres)
                if filas_top:
                    tabla_dashboard(filas_top, COLUMNAS_TOP, row_key="nombre", pagination=5)
                else:
                    estado_vacio_dashboard("Aún no hay productos pedidos.", "Cuando hagas tu primer pedido verás el ranking.", icono="shopping_bag")
            with distribucion_zone, tarjeta("Tus pedidos por estado", columna=6):
                estados: dict[str, int] = defaultdict(int)
                for pedido in pedidos:
                    estados[str(pedido.get("estado") or "sin estado")] += 1
                if estados:
                    donas([{"nombre": clave.replace("_", " "), "valor": valor} for clave, valor in sorted(estados.items(), key=lambda item: -item[1])])
                else:
                    estado_vacio_dashboard("No hay pedidos todavía.", "Tu actividad aparecerá cuando realices una compra.", icono="inventory_2")

            detalle_zone.clear()
            filas = filas_pedidos(pedidos, nombres)
            with detalle_zone, tarjeta(
                "Últimos pedidos",
                "Cada factura se descarga desde el documento generado por el backend.",
                columna=12,
                acciones=lambda: botones_exportar("pedidos_empresa", filas, COLUMNAS_PEDIDOS),
            ):
                tabla_dashboard(filas, COLUMNAS_PEDIDOS, row_key="pedido")
                for fila in filas:
                    if fila["factura_id"]:
                        ui.button(
                            f"PDF factura #{fila['factura_id']}",
                            icon="picture_as_pdf",
                            on_click=lambda pedido=fila: descargar_pdf(api, pedido),
                        ).props("flat dense")

            facturas_zone.clear()
            with facturas_zone, tarjeta(
                "Últimas facturas",
                "Documentos emitidos para tu empresa.",
                columna=12,
                acciones=lambda: botones_exportar(
                    "facturas_empresa",
                    facturas,
                    (
                        columna("numero_serie", "Factura"),
                        columna("fecha", "Fecha", tipo="fecha"),
                        columna("total", "Total", tipo="moneda"),
                        columna("estado", "Estado"),
                    ),
                ),
            ):
                if facturas:
                    for factura in facturas[:5]:
                        ui.link(
                            f"{factura.get('numero_serie') or 'Factura'} · "
                            f"{formatos.moneda(factura.get('total'))}",
                            f"/portal/factura-detalle?factura_id={factura.get('id') or ''}",
                        ).classes("orq-boton orq-boton--texto acetato-enlace-detalle")
                else:
                    estado_vacio_dashboard(
                        "Todavía no hay facturas.",
                        "Tus facturas aparecerán cuando se emitan.",
                        icono="receipt",
                    )

            sugerencias_zone.clear()
            titulo = str(datos["sugerencias"].get("titulo") or "Recomendaciones para tu empresa")
            with sugerencias_zone, tarjeta(titulo, "Sugerencias calculadas con tus compras y las de tu sector.", columna=12):
                recomendaciones(datos["sugerencias"], nombres, al_agregar=agregar_recomendado)

        async def cargar() -> None:
            _ = api.client
            ruta_sugerencias, parametros_sugerencias = ruta_recomendaciones()
            try:
                historial, pedidos, productos, sugerencias, categorias = await asyncio.gather(
                    asyncio.to_thread(api.get, "/api/v1/historial", params={"limite": 20}),
                    asyncio.to_thread(api.get, "/api/v1/pedidos", params={"limite": 20}),
                    asyncio.to_thread(api.get, "/api/v1/productos", params={"limite": 100}),
                    asyncio.to_thread(api.get, ruta_sugerencias, params=parametros_sugerencias),
                    asyncio.to_thread(api.get, "/api/v1/categorias", params={"limite": 100}),
                )
            except ErrorApi as error:
                cifras_zone.clear()
                mostrar_error(mensajes, error)
                return
            except Exception:
                cifras_zone.clear()
                with mensajes:
                    ui.label("No pudimos cargar tu panel. Inténtalo de nuevo.").classes("orq-error")
                return

            datos["facturas"] = leer_items(historial)
            datos["pedidos"] = leer_items(pedidos)
            datos["productos"] = leer_items(productos)
            datos["categorias"] = leer_items(categorias)
            datos["nombres"] = {
                int(producto["id"]): str(producto.get("nombre") or "")
                for producto in datos["productos"]
                if str(producto.get("id") or "").isdigit()
            }
            datos["sugerencias"] = sugerencias if isinstance(sugerencias, dict) else {}
            await cargar_pronostico()
            await pintar()

        async def _actualizar() -> None:
            await cargar_pronostico()
            await pintar()

        def cambiar_periodo(evento: Any) -> None:
            periodo["meses"] = str(evento.value)
            asyncio.create_task(_actualizar())

        selector.on_value_change(cambiar_periodo)
        asyncio.create_task(cargar())


__all__ = [
    "agregar_recomendado",
    "compras_por_categoria",
    "descargar_pdf",
    "en_plazo",
    "gasto_mensual",
    "id_empresa",
    "ids_carrito",
    "leer_items",
    "pagina_inicio",
    "resumen_cifras",
    "ruta_recomendaciones",
    "top_productos",
]
