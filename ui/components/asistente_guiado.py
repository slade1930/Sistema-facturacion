"""Asistente guiado de ML: catálogo cerrado de preguntas y selectores.

La interfaz no escribe preguntas en texto libre: elige una tarjeta, ajusta
parámetros con selectores y envía solo ``intencion`` y ``parametros`` al
endpoint guiado. La validación y la SQL siguen siendo responsabilidad del
backend.
"""

import asyncio
from datetime import date
from html import escape
from typing import Any, Callable

from nicegui import app, ui

from components.dashboard import (
    badge_texto,
    columna as columna_tabla,
    tabla_dashboard,
    tarjeta,
)
from components.forms import boton_orquidea, mostrar_error, selector_orquidea
from components.ml import (
    ALIAS_ASISTENTE,
    es_numero,
    motivo_no_disponible,
    numero_seguro,
    rotulo_modelo,
    sin_evaluar,
    texto_seguro,
)

RUTA_OPCIONES = "/api/v1/ml/opciones"
RUTA_GUIADA = "/api/v1/ml/asistente/consultar-guiada"
RUTA_ESTADO = "/api/v1/ml/estado"

ROL_ADMIN = "admin"
ROL_EMPRESA = "empresa"

MESES = {
    "": "Todos los meses",
    "1": "Enero",
    "2": "Febrero",
    "3": "Marzo",
    "4": "Abril",
    "5": "Mayo",
    "6": "Junio",
    "7": "Julio",
    "8": "Agosto",
    "9": "Septiembre",
    "10": "Octubre",
    "11": "Noviembre",
    "12": "Diciembre",
}
CANTIDADES = {"5": "5 resultados", "10": "10 resultados", "20": "20 resultados"}

# Intenciones del backend, con tarjetas alternativas que apuntan a la
# intención base. ``categoria`` solo filtra el selector de producto en la UI.
PREGUNTAS: tuple[dict[str, Any], ...] = (
    {
        "clave": "ventas_por_mes",
        "categoria": "Ventas",
        "etiqueta": "Ventas por mes",
        "ayuda": "Importe facturado en el mes elegido.",
        "intencion": "ventas_por_mes",
        "parametros": ("anio", "mes"),
    },
    {
        "clave": "comparacion_meses",
        "categoria": "Ventas",
        "etiqueta": "Comparación de meses",
        "ayuda": "Compara el mes elegido con el resto del año.",
        "intencion": "ventas_por_mes",
        "parametros": ("anio", "mes"),
    },
    {
        "clave": "ventas_por_cliente",
        "categoria": "Ventas",
        "etiqueta": "Ventas por cliente",
        "ayuda": "Facturación agrupada por cliente.",
        "intencion": "ventas_por_cliente",
        "parametros": ("anio", "empresa"),
    },
    {
        "clave": "empresas_mas_pedidos",
        "categoria": "Ventas",
        "etiqueta": "Empresas con más pedidos",
        "ayuda": "Empresas con más pedidos en el año elegido.",
        "intencion": "ventas_por_cliente",
        "parametros": ("anio",),
    },
    {
        "clave": "ventas_por_producto",
        "categoria": "Ventas",
        "etiqueta": "Ventas por producto",
        "ayuda": "Facturación de un producto en el periodo elegido.",
        "intencion": "ventas_por_producto",
        "parametros": ("anio", "categoria", "producto"),
    },
    {
        "clave": "tendencia_producto",
        "categoria": "Ventas",
        "etiqueta": "Tendencia de un producto",
        "ayuda": "Evolución de las ventas de un producto.",
        "intencion": "ventas_por_producto",
        "parametros": ("anio", "categoria", "producto"),
    },
    {
        "clave": "top_productos",
        "categoria": "Productos",
        "etiqueta": "Productos más vendidos",
        "ayuda": "Ranking de productos por cantidad vendida.",
        "intencion": "top_productos",
        "parametros": ("anio", "n"),
    },
    {
        "clave": "facturas_anuladas",
        "categoria": "Facturación",
        "etiqueta": "Facturas anuladas",
        "ayuda": "Facturas anuladas en el periodo elegido.",
        "intencion": "facturas_anuladas",
        "parametros": ("anio", "mes"),
    },
    {
        "clave": "facturas_en_revision",
        "categoria": "Facturación",
        "etiqueta": "Facturas en revisión",
        "ayuda": "Facturas pendientes de revisión contable.",
        "intencion": "facturas_en_revision",
        "parametros": ("anio", "empresa"),
        "roles": (ROL_ADMIN,),
    },
)

ETIQUETAS_INTENCION = {
    "ventas_por_mes": "Ventas por mes",
    "ventas_por_cliente": "Ventas por cliente",
    "ventas_por_producto": "Ventas por producto",
    "facturas_anuladas": "Facturas anuladas",
    "top_productos": "Productos más vendidos",
    "facturas_en_revision": "Facturas en revisión",
}


def consultar_opciones(api: Any) -> Any:
    return api.get(RUTA_OPCIONES)


def consultar_estado(api: Any) -> Any:
    return api.get(RUTA_ESTADO)


def consultar_guiada(
    api: Any, intencion: str, parametros: dict[str, Any]
) -> Any:
    """Única llamada al consultar: nunca se usa el modo de texto libre."""
    return api.post(
        RUTA_GUIADA,
        json={"intencion": intencion, "parametros": parametros},
    )


def preguntas_para(rol: str) -> list[dict[str, Any]]:
    return [
        pregunta
        for pregunta in PREGUNTAS
        if rol in tuple(pregunta.get("roles", (ROL_ADMIN, ROL_EMPRESA)))
    ]


def pregunta_por_clave(clave: Any) -> dict[str, Any] | None:
    return next((item for item in PREGUNTAS if item["clave"] == clave), None)


def pregunta_por_intencion(intencion: Any) -> dict[str, Any] | None:
    return next((item for item in PREGUNTAS if item["intencion"] == intencion), None)


def _entero(valor: Any) -> int | None:
    texto = texto_seguro(valor, "")
    return int(texto) if texto.isdigit() else None


def construir_parametros(
    pregunta: dict[str, Any],
    valores: dict[str, Any],
    empresa_id: Any = None,
) -> dict[str, Any]:
    """Convierte los selectores al contrato del backend, sin texto libre.

    La categoría no viaja: solo ordena el selector dependiente de producto.
    """
    parametros: dict[str, Any] = {}
    for nombre in pregunta.get("parametros", ()):
        if nombre == "empresa":
            numero = _entero(empresa_id)
            if numero is not None:
                parametros["empresa_id"] = numero
            continue
        if nombre == "categoria":
            # La categoría solo filtra el selector de producto; no viaja.
            continue
        numero = _entero(valores.get(nombre))
        if numero is None:
            continue
        if nombre == "producto":
            parametros["producto_id"] = numero
        else:
            parametros[nombre] = numero
    return parametros


def normalizar_opciones(respuesta: Any) -> dict[str, list[dict[str, Any]]]:
    """Tolerancia a respuestas ausentes o parciales del catálogo."""
    limpio: dict[str, list[dict[str, Any]]] = {}
    for clave in ("categorias", "productos", "empresas"):
        items = respuesta.get(clave) if isinstance(respuesta, dict) else None
        limpio[clave] = [item for item in (items or []) if isinstance(item, dict)]
    return limpio


def anios_disponibles() -> dict[str, str]:
    anio = date.today().year
    return {str(valor): str(valor) for valor in range(anio - 2, anio + 2)}


def opciones_de_catalogo(
    opciones: dict[str, list[dict[str, Any]]], rol: str
) -> dict[str, dict[str, str]]:
    """Opciones de los selectores a partir de lo que autoriza el backend."""
    categorias: dict[str, str] = {}
    for categoria in opciones.get("categorias", []):
        identificador = _entero(categoria.get("id"))
        if identificador is not None:
            categorias[str(identificador)] = texto_seguro(
                categoria.get("nombre"), "Categoría"
            )

    productos: dict[str, str] = {}
    por_categoria: dict[str, dict[str, str]] = {}
    for producto in opciones.get("productos", []):
        identificador = _entero(producto.get("id"))
        if identificador is None:
            continue
        nombre = texto_seguro(producto.get("nombre"), "Producto")
        productos[str(identificador)] = nombre
        categoria_id = _entero(producto.get("categoria_id"))
        if categoria_id is not None:
            por_categoria.setdefault(str(categoria_id), {})[
                str(identificador)
            ] = nombre

    empresas: dict[str, str] = {}
    if rol == ROL_ADMIN:
        for empresa in opciones.get("empresas", []):
            identificador = _entero(empresa.get("id"))
            if identificador is not None:
                empresas[str(identificador)] = texto_seguro(
                    empresa.get("nombre"), "Empresa"
                )

    return {
        "categorias": categorias,
        "productos": productos,
        "por_categoria": por_categoria,
        "empresas": empresas,
    }


def _almacen_usuario() -> Any:
    """Storage de usuario; en pruebas puede no existir contexto HTTP."""
    try:
        return app.storage.user
    except Exception:
        return None


def clave_historial(rol: str) -> str:
    return f"ml_asistente_recientes_{rol}"


def leer_recientes(rol: str) -> list[dict[str, Any]]:
    almacen = _almacen_usuario()
    if almacen is None:
        return []
    try:
        datos = almacen.get(clave_historial(rol), [])
    except Exception:
        return []
    if not isinstance(datos, (list, tuple)):
        return []
    return [dict(item) for item in datos if isinstance(item, dict)][:5]


def guardar_reciente(rol: str, entrada: dict[str, Any]) -> None:
    almacen = _almacen_usuario()
    if almacen is None:
        return
    try:
        actuales = [item for item in leer_recientes(rol) if item != entrada]
        almacen[clave_historial(rol)] = [dict(entrada), *actuales][:5]
    except Exception:
        pass


def _etiqueta_columna(clave: str) -> str:
    return clave.replace("_", " ").strip().capitalize()


def _estado_vacio_compacto(
    titulo: str, mensaje: str = "", icono: str = "chat"
) -> None:
    """Estado vacío breve: evita dos bloques grandes encadenados."""
    with (
        ui.element("div")
        .classes("db-estado-vacio db-estado-vacio--compacto w-full")
        .props('role="status"')
    ):
        ui.html(
            f'<span class="db-estado-vacio__icono" aria-hidden="true">{escape(icono)}</span>',
            sanitize=False,
        )
        ui.label(titulo).classes("db-card__titulo")
        if mensaje:
            ui.label(mensaje).classes("db-card__subtitulo")


def _pintar_cifras(resultado: Any) -> None:
    """Cifras reales del backend, sin derivar importes en la interfaz."""
    if not isinstance(resultado, dict):
        return
    cifras: list[tuple[str, str]] = []
    detalle = texto_seguro(resultado.get("detalle"), "")
    if detalle:
        cifras.append(("Detalle", detalle))
    total = texto_seguro(resultado.get("total"), "")
    if total:
        cifras.append(("Total", total))
    confianza = resultado.get("confianza")
    if es_numero(confianza):
        cifras.append(("Confianza", numero_seguro(confianza)))
    if not cifras:
        return
    with ui.element("div").classes("db-asistente-cifras w-full"):
        for etiqueta, valor in cifras:
            ui.label(f"{etiqueta}: {valor}").classes("db-asistente-cifra")


def pintar_tabla(resultado: Any) -> None:
    """Tabla pequeña de los datos del backend, sin inventar columnas."""
    if not isinstance(resultado, dict):
        return
    datos = [item for item in (resultado.get("datos") or []) if isinstance(item, dict)]
    if not datos:
        return
    claves: list[str] = []
    for fila in datos[:10]:
        for clave, valor in fila.items():
            texto = str(clave)
            if texto not in claves and not isinstance(valor, (dict, list)):
                claves.append(texto)
    claves = claves[:5]
    if not claves:
        return
    columnas = [
        columna_tabla(
            clave,
            _etiqueta_columna(clave),
            tipo="texto",
            alineacion=(
                "right"
                if all(es_numero(fila.get(clave)) for fila in datos[:10])
                and any(fila.get(clave) is not None for fila in datos[:10])
                else "left"
            ),
        )
        for clave in claves
    ]
    filas: list[dict[str, Any]] = []
    for indice, fila in enumerate(datos[:10]):
        limpia: dict[str, Any] = {"fila": str(indice)}
        for clave in claves:
            limpia[clave] = texto_seguro(fila.get(clave))
        filas.append(limpia)
    tabla_dashboard(filas, columnas, row_key="fila", titulo="Detalle de la respuesta")


async def montar_asistente_guiado(
    api: Any,
    *,
    rol: str,
    consultar_api: Callable[[Any, str, dict[str, Any]], Any] = consultar_guiada,
    consultar_estado_api: Callable[[Any], Any] = consultar_estado,
    consultar_opciones_api: Callable[[Any], Any] = consultar_opciones,
) -> None:
    """Dibuja catálogo, selectores, resultado e historial en la página."""
    estado_ui: dict[str, Any] = {"estado": {}}
    opciones_ui: dict[str, Any] = {
        "datos": normalizar_opciones(None),
        "catalogo": opciones_de_catalogo(normalizar_opciones(None), rol),
        "cargadas": False,
    }
    seleccion = {"clave": "ventas_por_mes"}
    controles: dict[str, Any] = {}
    botones: dict[str, Any] = {}
    opciones_activas: dict[str, Any] = {}
    empresa: Any = None

    with ui.element("div").classes("db-asistente w-full db-grilla"):
        ui.label(
            "Elige una pregunta y ajusta los filtros con los selectores. "
            "La respuesta usa solo los datos autorizados para tu rol."
        ).classes("db-card__subtitulo db-col-12 w-full")

        with tarjeta(
            "Preguntas sugeridas",
            f"{len(preguntas_para(rol))} preguntas frecuentes.",
            columna=8,
        ):
            categorias: dict[str, list[dict[str, Any]]] = {}
            for pregunta in preguntas_para(rol):
                categorias.setdefault(pregunta["categoria"], []).append(pregunta)
            for nombre, items in categorias.items():
                with ui.element("section").classes("db-asistente-grupo w-full"):
                    ui.label(nombre).classes("db-seccion-titulo")
                    with ui.element("div").classes("db-asistente-opciones w-full"):
                        for pregunta in items:
                            with ui.element("article").classes(
                                "db-asistente-opcion"
                            ) as articulo:
                                boton = boton_orquidea(
                                    pregunta["etiqueta"],
                                    lambda item=pregunta: elegir(item),
                                    variante="texto",
                                )
                                boton.classes("db-asistente-pregunta")
                                boton.props('type="button" data-acetato-pregunta')
                                botones[pregunta["clave"]] = boton
                                opciones_activas[pregunta["clave"]] = articulo
                                ui.label(pregunta["ayuda"]).classes(
                                    "db-asistente-ayuda"
                                )

        with tarjeta(
            "Ajusta tu pregunta",
            "Parámetros cerrados, sin texto libre.",
            columna=4,
        ) as panel_filtros:
            panel_filtros.classes("db-asistente-panel--filtros")
            controles_zone = ui.element("div").classes(
                "db-asistente-controles w-full"
            )
            boton_orquidea(
                "Consultar", lambda: asyncio.create_task(consultar())
            ).props('type="button" data-acetato-consultar')

        respuesta_zone = ui.element("div").classes("db-col-8 min-w-0 w-full")
        with respuesta_zone:
            fuente_zone = ui.element("div").classes("db-asistente-fuente w-full")
            with fuente_zone:
                rotulo_modelo({}, {}, ALIAS_ASISTENTE, sugerencia=True)
            estado_consulta = ui.element("div").classes("w-full")
            contenido_respuesta = ui.element("div").classes("w-full")
            with contenido_respuesta:
                with tarjeta("Respuesta", "Sugerencia automática", columna=12):
                    _estado_vacio_compacto(
                        "Elige una pregunta y pulsa Consultar para ver una respuesta.",
                        "Los resultados se muestran con su fuente y sus datos.",
                    )

        with tarjeta(
            "Consultas recientes", "Guardamos tus últimas cinco consultas.", columna=4
        ):
            historial_zone = ui.element("div").classes(
                "db-asistente-recientes w-full"
            )
            with historial_zone:
                _estado_vacio_compacto("Todavía no hay consultas recientes.", "")

    def resaltar() -> None:
        for clave, boton in botones.items():
            activa = clave == seleccion["clave"]
            clases_boton = "db-asistente-pregunta--activa --activa"
            if activa:
                boton.classes(add=clases_boton)
                boton.props('aria-pressed="true"')
                opciones_activas[clave].classes(add="db-asistente-opcion--activa")
            else:
                boton.classes(remove=clases_boton)
                boton.props('aria-pressed="false"')
                opciones_activas[clave].classes(remove="db-asistente-opcion--activa")

    def productos_visibles(categoria_id: str = "") -> dict[str, str]:
        catalogo = opciones_ui["catalogo"]
        if categoria_id and categoria_id in catalogo["por_categoria"]:
            return catalogo["por_categoria"][categoria_id]
        return catalogo["productos"]

    def actualizar_productos(valor: Any = None) -> None:
        selector = controles.get("producto")
        if selector is None:
            return
        elegida = str(controles.get("categoria").value or "") if controles.get("categoria") else ""
        seleccionado = str(valor if valor is not None else "")
        selector.set_options(
            {"": "Todos los productos", **productos_visibles(elegida)},
            value=seleccionado,
        )

    def pintar_selectores() -> None:
        nonlocal empresa
        controles.clear()
        controles_zone.clear()
        empresa = None
        pregunta = pregunta_por_clave(seleccion["clave"])
        if pregunta is None:
            return
        with controles_zone:
            if not opciones_ui["cargadas"]:
                _estado_vacio_compacto(
                    "Las opciones del catálogo no están disponibles.",
                    "Puedes consultar igual; vuelve a intentarlo en unos momentos.",
                    icono="info",
                )
            if rol == ROL_ADMIN:
                with ui.element("div").classes("db-asistente-control"):
                    empresa = selector_orquidea(
                        "Empresa",
                        {
                            "": "Todas las empresas",
                            **opciones_ui["catalogo"]["empresas"],
                        },
                        value="",
                        buscar=False,
                    )
            for nombre in pregunta.get("parametros", ()):
                with ui.element("div").classes("db-asistente-control"):
                    if nombre == "anio":
                        controles["anio"] = selector_orquidea(
                            "Año",
                            {"": "Todos los años", **anios_disponibles()},
                            value=str(date.today().year),
                            buscar=False,
                        )
                    elif nombre == "mes":
                        controles["mes"] = selector_orquidea(
                            "Mes", MESES, value="", buscar=False
                        )
                    elif nombre == "categoria":
                        controles["categoria"] = selector_orquidea(
                            "Categoría",
                            {
                                "": "Todas las categorías",
                                **opciones_ui["catalogo"]["categorias"],
                            },
                            value="",
                            buscar=False,
                            on_change=lambda _: actualizar_productos(),
                        )
                    elif nombre == "producto":
                        controles["producto"] = selector_orquidea(
                            "Producto",
                            {"": "Todos los productos", **productos_visibles()},
                            value="",
                            buscar=False,
                        )
                    elif nombre == "n":
                        controles["n"] = selector_orquidea(
                            "Cantidad", CANTIDADES, value="5", buscar=False
                        )

    def pintar_historial() -> None:
        historial_zone.clear()
        recientes = leer_recientes(rol)
        with historial_zone:
            if not recientes:
                _estado_vacio_compacto("Todavía no hay consultas recientes.", "")
                return
            for entrada in recientes:
                with ui.element("div").classes("db-asistente-reciente w-full"):
                    ui.label(str(entrada.get("etiqueta") or "Consulta")).classes(
                        "db-card__subtitulo"
                    )
                    boton_orquidea(
                        "Repetir",
                        lambda item=entrada: asyncio.create_task(repetir(item)),
                        variante="texto",
                    ).props('type="button" data-acetato-repetir')

    def elegir(pregunta: dict[str, Any]) -> None:
        seleccion["clave"] = pregunta["clave"]
        resaltar()
        pintar_selectores()

    async def cargar_opciones() -> None:
        try:
            respuesta = await asyncio.to_thread(consultar_opciones_api, api)
        except Exception:
            opciones_ui["cargadas"] = False
            pintar_selectores()
            return
        opciones_ui["datos"] = normalizar_opciones(respuesta)
        opciones_ui["catalogo"] = opciones_de_catalogo(
            opciones_ui["datos"], rol
        )
        opciones_ui["cargadas"] = True
        pintar_selectores()

    async def cargar_estado() -> None:
        try:
            estado_ui["estado"] = await asyncio.to_thread(consultar_estado_api, api)
        except Exception:
            return
        fuente_zone.clear()
        with fuente_zone:
            rotulo_modelo(
                estado_ui["estado"], None, ALIAS_ASISTENTE, sugerencia=True
            )

    async def consultar() -> None:
        pregunta = pregunta_por_clave(seleccion["clave"])
        if pregunta is None:
            return
        valores = {
            nombre: getattr(selector, "value", None)
            for nombre, selector in controles.items()
        }
        parametros = construir_parametros(
            pregunta, valores, empresa.value if empresa is not None else None
        )

        # La respuesta anterior sigue visible mientras llega la nueva: evita
        # el parpadeo del skeleton heredado.
        estado_consulta.clear()
        with estado_consulta:
            ui.label("Consultando…").classes("db-card__subtitulo")
        try:
            respuesta = await asyncio.to_thread(
                consultar_api, api, pregunta["intencion"], parametros
            )
        except Exception as error:
            estado_consulta.clear()
            contenido_respuesta.clear()
            with contenido_respuesta:
                with tarjeta("Respuesta", "Sugerencia automática", columna=12):
                    mostrar_error(contenido_respuesta, error)
            return

        estado_consulta.clear()
        modelo = respuesta.get("modelo") if isinstance(respuesta, dict) else None
        fuente_zone.clear()
        with fuente_zone:
            rotulo_modelo(
                estado_ui["estado"], modelo, ALIAS_ASISTENTE, sugerencia=True
            )

        evaluado = isinstance(respuesta, dict) and bool(respuesta.get("evaluado"))
        resultado = respuesta.get("resultado") if isinstance(respuesta, dict) else None
        contenido_respuesta.clear()
        with contenido_respuesta:
            if not evaluado:
                mensaje = texto_seguro(
                    resultado.get("respuesta") if isinstance(resultado, dict) else None,
                    "",
                )
                if not mensaje:
                    mensaje = motivo_no_disponible(
                        resultado,
                        estado_ui["estado"],
                        modelo,
                        ALIAS_ASISTENTE,
                    )
                sin_evaluar(mensaje, titulo="Asistente no disponible")
                return
            intencion = str(
                resultado.get("intencion")
                if isinstance(resultado, dict) and resultado.get("intencion")
                else pregunta["intencion"]
            )
            with tarjeta("Respuesta", "Sugerencia automática", columna=12):
                ui.label(
                    f"Entendí tu pregunta como: "
                    f"{ETIQUETAS_INTENCION.get(intencion, intencion)}"
                ).classes("db-card__subtitulo w-full")
                badge_texto("Consulta guiada", tono="info", icono="psychology")
                texto_respuesta = (
                    texto_seguro(resultado.get("respuesta"), "")
                    if isinstance(resultado, dict)
                    else ""
                )
                if texto_respuesta:
                    with ui.element("div").classes("db-asistente-respuesta w-full"):
                        ui.label(texto_respuesta)
                else:
                    _estado_vacio_compacto(
                        "Todavía no hay una respuesta para mostrar.",
                        "Prueba con otra pregunta del catálogo.",
                    )
                _pintar_cifras(resultado)
                pintar_tabla(resultado)

        guardar_reciente(
            rol,
            {
                "clave": pregunta["clave"],
                "etiqueta": pregunta["etiqueta"],
                "intencion": intencion,
                "parametros": parametros,
            },
        )
        pintar_historial()

    async def repetir(entrada: dict[str, Any]) -> None:
        pregunta = pregunta_por_clave(entrada.get("clave")) or pregunta_por_intencion(
            entrada.get("intencion")
        )
        if pregunta is None:
            return
        parametros = entrada.get("parametros")
        parametros = parametros if isinstance(parametros, dict) else {}
        seleccion["clave"] = pregunta["clave"]
        resaltar()
        pintar_selectores()
        if empresa is not None and "empresa_id" in parametros:
            empresa.value = str(parametros["empresa_id"])
        destinos = {"anio": "anio", "mes": "mes", "n": "n", "producto_id": "producto"}
        for nombre, valor in parametros.items():
            destino = destinos.get(nombre)
            if destino not in controles:
                continue
            if destino == "producto" and "categoria" in pregunta["parametros"]:
                categoria = next(
                    (
                        str(item["id"])
                        for item in opciones_ui["datos"].get("productos", [])
                        if str(_entero(item.get("id")) or "") == str(valor)
                        and _entero(item.get("categoria_id")) is not None
                    ),
                    "",
                )
                selector_categoria = controles.get("categoria")
                if selector_categoria is not None and categoria:
                    selector_categoria.value = categoria
                    actualizar_productos(valor)
            controles[destino].value = str(valor)
        await consultar()

    resaltar()
    pintar_selectores()
    pintar_historial()
    asyncio.create_task(cargar_opciones())
    asyncio.create_task(cargar_estado())


__all__ = [
    "CANTIDADES",
    "ETIQUETAS_INTENCION",
    "MESES",
    "PREGUNTAS",
    "RUTA_ESTADO",
    "RUTA_GUIADA",
    "RUTA_OPCIONES",
    "anios_disponibles",
    "clave_historial",
    "consultar_estado",
    "consultar_guiada",
    "consultar_opciones",
    "construir_parametros",
    "guardar_reciente",
    "leer_recientes",
    "montar_asistente_guiado",
    "normalizar_opciones",
    "opciones_de_catalogo",
    "pintar_tabla",
    "pregunta_por_clave",
    "pregunta_por_intencion",
    "preguntas_para",
]
