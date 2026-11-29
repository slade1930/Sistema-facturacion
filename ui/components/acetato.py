"""Componentes compartidos de ACETATO.

Todas las pantallas migradas usan estas piezas. Los nombres son los del
sistema de diseño; por dentro reutilizan los componentes probados de ORQUÍDEA
para no duplicar lógica de negocio ni formatos.
"""

from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from html import escape
from typing import Any, Callable, Iterator
from urllib.parse import quote

from nicegui import ui

from components.acetato_recursos import color_token
from components.forms import (
    boton_orquidea,
    campo_orquidea,
    confirmar_accion,
    esqueleto as esqueleto_forms,
    mensaje_error,
    numero_orquidea,
    seccion_formulario as seccion_forms,
    selector_orquidea,
)
from components.shared import (
    estado_cargando as cargando_legacy,
    estado_vacio as vacio_legacy,
    precio_con_descuento,
    sello_estado as sello_legacy,
    tabla_orquidea,
    ticket_documento as documento_base,
    ticket_factura,
    ticket_resumen,
)


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def formatear_plano(valor: Any, decimales: int = 2) -> str:
    """Mismo formato de importes que ya usa el sistema: punto decimal fijo."""
    return f"{_decimal(valor):.{decimales}f}"


@contextmanager
def panel_vidrio(*, titulo: str | None = None, ayuda: str | None = None) -> Iterator[Any]:
    """Superficie translúcida con borde de luz; sin sombra de tarjeta."""
    with ui.element("section").classes("acetato-panel acetato-panel--vidrio w-full") as panel:
        if titulo:
            ui.label(titulo).classes("acetato-titulo")
        if ayuda:
            ui.label(ayuda).classes("acetato-ayuda")
        yield panel


def encabezado_pagina(titulo: str, *, migas: str | None = None) -> Any:
    """Un único H1 visible por pantalla."""
    with ui.element("header").classes("acetato-cabecera-pagina w-full") as cabecera:
        if migas:
            ui.html(
                f'<span class="orq-migas">{escape(migas)}</span>', sanitize=False
            )
        ui.html(
            f'<h1 class="acetato-titulo orq-titulo">{escape(titulo)}</h1>',
            sanitize=False,
        )
    return cabecera


def kpi(
    etiqueta: str,
    valor: Any,
    *,
    dinero: bool = False,
    decimales: int = 0,
) -> Any:
    """Cifra que cuenta una vez al entrar en pantalla."""
    numero = _decimal(valor)
    texto = formatear_plano(numero, 2 if dinero else decimales)
    with ui.element("article").classes(
        "acetato-kpi acetato-kpi--dinero w-full" if dinero else "acetato-kpi w-full"
    ) as articulo:
        articulo.props(
            f'data-acetato-kpi data-valor="{escape(texto, quote=True)}" '
            f'data-formato="plano"'
        )
        ui.label(etiqueta).classes("acetato-kpi-etiqueta")
        ui.label(texto).classes("acetato-kpi-valor orq-total")
    return articulo


def segmentado(
    opciones: list[tuple[str, str]],
    valor: str,
    al_cambiar: Callable[[str], None],
    *,
    etiqueta: str = "",
) -> Any:
    """Control con faja deslizante, no botones sueltos."""
    with ui.element("div").classes("acetato-segmentado w-full") as control:
        if etiqueta:
            ui.label(etiqueta).classes("acetato-ayuda")
        with ui.row().classes("w-full gap-0 items-center") as fila:
            fila.classes("acetato-segmentado-fila")
            for clave, texto in opciones:
                activa = clave == valor

                def seleccionar(clave: str = clave) -> None:
                    al_cambiar(clave)

                boton = ui.button(texto, on_click=seleccionar).props(
                    'type="button" data-acetato-opcion'
                )
                clases = "acetato-segmentado-opcion orq-boton orq-boton--texto"
                if activa:
                    clases += " acetato-segmentado-opcion--activa --activa"
                    boton.props('aria-current="true"')
                boton.classes(clases)
        ui.element("span").classes("acetato-faja")
    return control


def grafico(
    facturas: list[dict[str, Any]], *, titulo: str = "Compras en el tiempo"
) -> Any:
    """Curva suave con ui.echart y colores leídos desde tokens.css."""
    if not facturas:
        return vacio_legacy("Todavía no hay compras para graficar.")

    por_fecha: dict[str, float] = {}
    for factura in facturas:
        fecha = str(factura.get("fecha") or "Sin fecha")[:10]
        try:
            importe = float(_decimal(factura.get("total")))
        except (TypeError, ValueError):
            importe = 0.0
        por_fecha[fecha] = por_fecha.get(fecha, 0.0) + importe

    fechas = list(por_fecha)[:12]
    importes = [round(por_fecha[fecha], 2) for fecha in fechas]
    opcion = {
        "animationDuration": 480,
        "grid": {"left": 8, "right": 12, "top": 18, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis"},
        "xAxis": {
            "type": "category",
            "data": fechas,
            "boundaryGap": False,
            "axisLine": {"lineStyle": {"color": color_token("lila-borde")}},
            "axisLabel": {"color": color_token("anulada"), "fontSize": 12},
        },
        "yAxis": {
            "type": "value",
            "axisLabel": {"color": color_token("anulada"), "fontSize": 12},
            "splitLine": {"lineStyle": {"color": color_token("lila")}},
        },
        "series": [
            {
                "name": titulo,
                "type": "line",
                "smooth": True,
                "showSymbol": False,
                "data": importes,
                "lineStyle": {"color": color_token("violeta"), "width": 3},
                "itemStyle": {"color": color_token("fucsia")},
                "areaStyle": {"color": color_token("lila")},
            }
        ],
    }
    return ui.echart(opcion).classes("acetato-grafico w-full")


def anillo(datos: list[tuple[str, Any]], *, titulo: str = "Por categoría") -> Any:
    """Anillo con leyenda; los colores salen de los tokens de ACETATO."""
    if not datos:
        return vacio_legacy("Todavía no hay categorías para mostrar.")

    nombres = [nombre for nombre, _ in datos[:6]]
    valores = [float(_decimal(valor)) for _, valor in datos[:6]]
    palette = (
        color_token("violeta"),
        color_token("fucsia"),
        color_token("violeta-hondo"),
        color_token("fucsia-tinta"),
        color_token("alerta"),
        color_token("exito"),
    )
    opcion = {
        "animationDuration": 480,
        "tooltip": {"trigger": "item"},
        "color": list(palette),
        "series": [
            {
                "type": "pie",
                "radius": ["58%", "82%"],
                "center": ["50%", "50%"],
                "label": {"show": False},
                "data": [
                    {"name": nombre, "value": valor}
                    for nombre, valor in zip(nombres, valores)
                ],
            }
        ],
    }
    with ui.column().classes("w-full gap-2"):
        ui.label(titulo).classes("acetato-ayuda")
        ui.echart(opcion).classes("acetato-grafico acetato-anillo w-full")
        with ui.row().classes("acetato-leyenda w-full flex-wrap gap-3"):
            for indice, nombre in enumerate(nombres):
                ui.label(nombre).classes("acetato-leyenda-item")
    return None


def sello_estado(estado: str) -> Any:
    """Sello de tinta; el único golpe visual fuerte del sistema."""
    return sello_legacy(estado)


def precio_oferta(
    precio: Any, descuento_pct: Any = 0, *, etiqueta: str = ""
) -> Any:
    """Etiqueta de precio con el anterior tachado, nunca un sello rotado."""
    descuento = _decimal(descuento_pct)
    neto = precio_con_descuento(precio, descuento)
    with ui.element("div").classes("acetato-precio w-full gap-2 items-end flex-wrap"):
        if etiqueta:
            ui.label(etiqueta).classes("acetato-precio-etiqueta")
        if descuento > 0:
            ui.label(f"−{formatear_plano(descuento, 0)} %").classes(
                "acetato-etiqueta-oferta"
            )
            ui.label(formatear_plano(precio, 2)).classes("acetato-precio-anterior")
        ui.label(neto).classes("acetato-precio-actual")
    return None


def _url_imagen(valor: Any) -> str | None:
    """Convierte la ruta guardada en una URL segura para la tarjeta."""
    texto = str(valor or "").strip()
    if not texto or ".." in texto or "\\" in texto:
        return None
    if texto.startswith(("http://", "https://")):
        return texto
    if texto.startswith("media/"):
        nombre = texto.rsplit("/", 1)[-1]
        return f"/media/{quote(nombre)}" if nombre else None
    return None


def ficha_producto(
    producto: dict[str, Any],
    *,
    al_agregar: Callable[[dict[str, Any], float, str], None] | None = None,
    cantidad: float = 1,
    envases: dict[str, str] | None = None,
    gestion: bool = False,
    disponible: bool = True,
) -> Any:
    """Hoja de acetato con esquina troquelada, nombre, marca y oferta.

    La misma ficha sirve al catálogo de la empresa y a la vista previa del
    administrador; allí solo cambia la acción que se ofrece.
    """
    descuento = producto.get("descuento_pct")
    with ui.element("article").classes("acetato-ficha w-full") as ficha:
        ui.element("span").classes("acetato-ficha-esquina")
        url_imagen = _url_imagen(producto.get("imagen"))
        if url_imagen:
            imagen = ui.image(url_imagen).classes("acetato-ficha-imagen")
            imagen.props["alt"] = str(producto.get("nombre") or "Producto")
        if not disponible:
            ui.label("No disponible").classes("acetato-ficha-estado")
        marca = str(producto.get("marca") or "").strip()
        if marca:
            ui.label(marca.upper()).classes("acetato-ficha-marca")
        ui.label(str(producto.get("nombre") or "Producto")).classes(
            "acetato-ficha-nombre"
        )
        with ui.row().classes("w-full justify-between flex-wrap gap-2"):
            presentacion = str(producto.get("presentacion") or "").strip()
            if presentacion:
                ui.label(presentacion).classes("acetato-ficha-presentacion")
            sku = str(producto.get("sku") or "").strip()
            if sku:
                ui.label(f"SKU {sku}").classes("acetato-ficha-sku")
        precio_oferta(producto.get("precio_unidad"), descuento, etiqueta="Unidad")
        precio_oferta(producto.get("precio_caja"), descuento, etiqueta="Caja")
        if producto.get("permite_media_caja") and producto.get(
            "precio_media_caja"
        ) is not None:
            precio_oferta(
                producto.get("precio_media_caja"),
                descuento,
                etiqueta="Media caja",
            )

        selector: Any = None
        if al_agregar and envases:
            selector = selector_orquidea(
                "Presentación", envases, value=next(iter(envases)), buscar=False
            )
            selector.classes("acetato-ficha-envase")
        cantidad_actual = {"valor": float(cantidad)}

        def sumar(diferencia: float) -> None:
            cantidad_actual["valor"] = max(0.01, cantidad_actual["valor"] + diferencia)
            etiqueta_cantidad.text = formatear_plano(cantidad_actual["valor"], 2)

        if al_agregar:
            with ui.row().classes("acetato-ficha-cantidad w-full items-center gap-2"):
                menos = ui.button("−").props("type=button").classes("acetato-cantidad-boton")
                menos.on_click(lambda: sumar(-1))
                etiqueta_cantidad = ui.label(
                    formatear_plano(cantidad_actual["valor"], 2)
                ).classes("acetato-cantidad-valor")
                mas = ui.button("+").props("type=button").classes("acetato-cantidad-boton")
                mas.on_click(lambda: sumar(1))
            boton = boton_orquidea(
                "Añadir al carrito",
                lambda: al_agregar(
                    producto,
                    cantidad_actual["valor"],
                    str(selector.value) if selector else "caja",
                ),
            )
            boton.classes("w-full acetato-boton-volar")
            boton.props("data-acetato-volar")
            if not disponible:
                boton.disable()
        if gestion:
            ui.link("Gestionar", "/admin/catalogo").classes(
                "orq-boton orq-boton--texto acetato-gestion"
            )
    return ficha


def carpeta_ofertas(
    productos: list[dict[str, Any]],
    *,
    sector: str = "",
    limite: int = 4,
) -> Any | None:
    """Carpeta de plástico con las mejores ofertas; se oculta si no hay."""
    ofertas = [
        producto
        for producto in productos
        if _decimal(producto.get("descuento_pct")) > 0
    ]
    ofertas.sort(key=lambda item: _decimal(item.get("descuento_pct")), reverse=True)
    ofertas = ofertas[:limite]
    if not ofertas:
        return None

    with ui.element("section").classes("acetato-carpeta w-full") as carpeta:
        ui.element("span").classes("acetato-carpeta-lomo")
        boton = ui.html(
            '<button type="button" class="acetato-carpeta-tapa" '
            'data-acetato-carpeta aria-expanded="false" '
            'aria-label="Abrir las ofertas">'
            f'<span>Ofertas</span><small>{escape(sector)} · {len(ofertas)}</small>'
            "</button>",
            sanitize=False,
        )
        with ui.element("div").classes("acetato-carpeta-hojas w-full"):
            for producto in ofertas:
                ui.html(
                    '<div class="acetato-carpeta-hoja">'
                    f'<span>{escape(str(producto.get("nombre") or ""))}</span>'
                    f'<span>−{formatear_plano(producto.get("descuento_pct"), 0)} %</span>'
                    "</div>",
                    sanitize=False,
                )
    return carpeta


def tabla_datos(
    columnas: list[dict[str, Any]],
    filas: list[dict[str, Any]],
    *,
    row_key: str = "id",
    titulo: str | None = None,
    celdas_movil: dict[str, Callable[[dict[str, Any]], str]] | None = None,
) -> Any:
    """Tabla con lista apilada que conserva sellos y acciones en móvil."""
    columnas_limp = [dict(columna) for columna in columnas]
    tabla = tabla_orquidea(
        columnas_limp,
        filas,
        row_key=row_key,
        titulo=titulo,
        celdas_movil=celdas_movil,
    )
    tabla.classes("acetato-tabla")
    return tabla


@contextmanager
def seccion_formulario(
    titulo: str, ayuda: str | None = None, *, rejilla: bool = True
) -> Iterator[Any]:
    with seccion_forms(titulo, ayuda, rejilla=rejilla) as seccion:
        seccion.classes("acetato-seccion")
        yield seccion


def campo(etiqueta: str, **kwargs: Any) -> Any:
    campo_ui = campo_orquidea(etiqueta, **kwargs)
    campo_ui.classes("acetato-campo")
    return campo_ui


def estado_vacio(mensaje: str, accion: str | None = None) -> Any:
    vacio = vacio_legacy(mensaje, accion)
    vacio.classes("acetato-vacio")
    return vacio


def esqueleto(alto: int = 16, ancho: str = "100%") -> Any:
    elemento = esqueleto_forms(alto, ancho)
    elemento.classes("acetato-esqueleto")
    return elemento


def estado_cargando(filas: int = 3) -> Any:
    contenedor = cargando_legacy(filas)
    contenedor.classes("acetato-cargando")
    return contenedor


def confirmacion(
    titulo: str,
    texto: str,
    al_confirmar: Callable[[], None],
    *,
    etiqueta_confirmar: str = "Confirmar",
    peligro: bool = True,
) -> Any:
    dialogo = confirmar_accion(
        titulo,
        texto,
        al_confirmar,
        etiqueta_confirmar=etiqueta_confirmar,
        peligro=peligro,
    )
    return dialogo


def documento(**kwargs: Any) -> Any:
    """Única entrada para los sitios que antes armaban el ticket a mano."""
    return documento_base(**kwargs)


def ticket_documento(**kwargs: Any) -> Any:
    """Alias legible para las páginas que muestran pedidos y comprobantes."""
    return documento_base(**kwargs)


def resumen_documento(
    totales: dict[str, Any],
    lineas: list[dict[str, Any]] | None = None,
    *,
    titulo: str = "Resumen de la factura",
) -> Any:
    ticket = ticket_resumen(totales, lineas, titulo=titulo)
    ticket.classes("acetato-ticket")
    return ticket


def error_usuario(contenedor: Any, mensaje: str) -> Any:
    rotulo = mensaje_error(mensaje)
    rotulo.classes("acetato-error")
    return rotulo


__all__ = [
    "anillo",
    "campo",
    "carpeta_ofertas",
    "confirmacion",
    "documento",
    "encabezado_pagina",
    "error_usuario",
    "esqueleto",
    "estado_cargando",
    "estado_vacio",
    "ficha_producto",
    "formatear_plano",
    "grafico",
    "kpi",
    "mensaje_error",
    "numero_orquidea",
    "panel_vidrio",
    "precio_oferta",
    "resumen_documento",
    "seccion_formulario",
    "selector_orquidea",
    "sello_estado",
    "tabla_datos",
    "ticket_documento",
]
