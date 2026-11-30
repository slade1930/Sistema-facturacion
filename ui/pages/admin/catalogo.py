"""Catálogo global: productos y categorías del administrador; etapa C2."""

import asyncio
import base64
import json
from datetime import datetime, timezone
from typing import Any

from nicegui import ui

from components.admin import (
    SECTORES_ADMIN,
    AccionesFila,
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    numero,
    tabla_admin,
    texto,
)
from components.admin.constantes import OPCIONES_STOCK
from components.dashboard import dashboard_admin
from components.admin.formato import dinero, fecha_hora
from components.acetato import ficha_producto, panel_vidrio
from components.forms import (
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    numero_orquidea,
    selector_orquidea,
)
from components.shared import en_oferta, estado_cargando, precio_con_descuento
from state.cliente_api import ErrorApi

LIMITE = 100

COLUMNAS_PRODUCTOS = (
    {"name": "nombre", "label": "Producto", "field": "nombre", "align": "left"},
    {"name": "sku", "label": "SKU", "field": "sku", "align": "left"},
    {"name": "categoria", "label": "Categoría", "field": "categoria_nombre", "align": "left"},
    {"name": "sector", "label": "Sector", "field": "sector", "align": "left"},
    {"name": "marca", "label": "Marca", "field": "marca", "align": "left"},
    {
        "name": "presentacion",
        "label": "Presentación",
        "field": "presentacion",
        "align": "left",
    },
    {"name": "oferta", "label": "Oferta", "field": "oferta", "align": "left"},
    {
        "name": "precio_caja_oferta",
        "label": "Precio caja oferta",
        "field": "precio_caja_oferta",
        "align": "right",
    },
    {
        "name": "precio_unidad_oferta",
        "label": "Precio unidad oferta",
        "field": "precio_unidad_oferta",
        "align": "right",
    },
    {
        "name": "precio_caja",
        "label": "Precio caja",
        "field": "precio_caja",
        "align": "right",
        "dinero": True,
    },
    {
        "name": "precio_unidad",
        "label": "Precio unidad",
        "field": "precio_unidad",
        "align": "right",
        "dinero": True,
    },
    {
        "name": "existencias",
        "label": "Existencias",
        "field": "existencias",
        "align": "right",
    },
    {
        "name": "minimo",
        "label": "Mínimo",
        "field": "stock_minimo",
        "align": "right",
    },
    {"name": "estado", "label": "Estado", "field": "estado", "align": "left"},
    {
        "name": "fecha_creacion",
        "label": "Creado",
        "field": "fecha_creacion",
        "align": "left",
        "hora": True,
    },
    {
        "name": "fecha_actualizacion",
        "label": "Actualizado",
        "field": "fecha_actualizacion",
        "align": "left",
        "hora": True,
    },
)

COLUMNAS_CATEGORIAS = (
    {"name": "nombre", "label": "Categoría", "field": "nombre", "align": "left"},
    {"name": "sector", "label": "Sector", "field": "sector", "align": "left"},
    {
        "name": "total",
        "label": "Productos",
        "field": "total_productos",
        "align": "right",
    },
)


def listar_productos(api: Any, filtros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/catalogo/productos", params=filtros)


def listar_categorias(api: Any, filtros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/catalogo/categorias", params=filtros)


def obtener_producto(api: Any, producto_id: int) -> dict[str, Any]:
    """Lee la ficha completa antes de editar, con sus fechas de auditoría."""
    respuesta = api.get(f"/api/v1/admin/catalogo/productos/{producto_id}")
    return dict(respuesta) if isinstance(respuesta, dict) else {}


def guardar_producto(
    api: Any, producto_id: int | None, datos: dict[str, Any]
) -> dict[str, Any]:
    if producto_id is None:
        return api.post("/api/v1/admin/catalogo/productos", json=datos)
    return api.put(f"/api/v1/admin/catalogo/productos/{producto_id}", json=datos)


def cambiar_estado_producto(api: Any, producto_id: int, activo: bool) -> dict[str, Any]:
    """Da de alta o de baja un producto sin borrar su historial."""
    return api.put(
        f"/api/v1/admin/catalogo/productos/{producto_id}/estado",
        json={"activo": activo},
    )


def guardar_imagen_producto(
    api: Any,
    producto_id: int,
    nombre: str,
    contenido: bytes,
    tipo: str,
) -> dict[str, Any]:
    """Sube la foto del producto al endpoint de administración."""
    return api.post(
        f"/api/v1/admin/catalogo/productos/{producto_id}/imagen",
        files={"archivo": (nombre, contenido, tipo)},
    )


def guardar_categoria(
    api: Any, categoria_id: int | None, datos: dict[str, Any]
) -> dict[str, Any]:
    if categoria_id is None:
        return api.post("/api/v1/admin/catalogo/categorias", json=datos)
    return api.put(f"/api/v1/admin/catalogo/categorias/{categoria_id}", json=datos)


def eliminar_categoria(api: Any, categoria_id: int) -> None:
    """Borra una categoría vacía; el backend conserva las que tienen productos."""
    api.delete(f"/api/v1/admin/catalogo/categorias/{categoria_id}")


def filtrar_stock(productos: list[dict[str, Any]], opcion: str) -> list[dict[str, Any]]:
    """Filtro elegido por la persona: el backend no expone este parámetro."""
    if opcion == "con":
        return [item for item in productos if numero(item.get("existencias")) > 0]
    if opcion == "sin":
        return [item for item in productos if numero(item.get("existencias")) == 0]
    if opcion == "bajo":
        return [
            item
            for item in productos
            if numero(item.get("existencias")) < numero(item.get("stock_minimo"))
        ]
    return productos


def _sector(valor: Any) -> str:
    clave = str(valor or "")
    return SECTORES_ADMIN.get(clave, clave or "—")


def _filas_productos(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas = []
    for producto in items:
        fila = dict(producto)
        fila["sector"] = _sector(producto.get("sector"))
        fila["marca"] = str(producto.get("marca") or "").strip() or "—"
        fila["presentacion"] = str(producto.get("presentacion") or "").strip() or "—"
        descuento = producto.get("descuento_pct") or 0
        fila["oferta"] = (
            f"{descuento} %" if en_oferta(producto) else "—"
        )
        fila["precio_caja_oferta"] = precio_con_descuento(
            producto.get("precio_caja"), descuento
        )
        fila["precio_unidad_oferta"] = precio_con_descuento(
            producto.get("precio_unidad"), descuento
        )
        fila["estado"] = "Activo" if producto.get("estado_activo") else "Inactivo"
        filas.append(fila)
    return filas


def _decimal(valor: Any) -> str:
    if valor is None or str(valor).strip() == "":
        return "0"
    return str(valor)


def _etiquetar_subida() -> None:
    """Nombre accesible para el botón y el input que genera Quasar."""
    etiqueta = json.dumps("Seleccionar imagen del producto")
    try:
        ui.run_javascript(
            "setTimeout(() => {"
            "document.querySelectorAll('.q-uploader').forEach((raiz) => {"
            "const boton = raiz.querySelector('[role=\"button\"]');"
            "const entrada = raiz.querySelector('input[type=\"file\"]');"
            f"if (boton) boton.setAttribute('aria-label', {etiqueta});"
            f"if (entrada) entrada.setAttribute('aria-label', {etiqueta});"
            "if (boton && entrada && boton.contains(entrada)) {"
            "boton.parentElement.appendChild(entrada);"
            "}"
            "if (entrada) entrada.style.display = 'none';"
            "});"
            "}, 100)"
        )
    except Exception:
        pass


@ui.page("/admin/catalogo")
async def pagina_catalogo_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    dashboard_admin("Productos del catálogo", ruta_activa="/admin/catalogo")

    api = cliente_admin()
    mensajes = ui.column().classes("w-full")
    editando: dict[str, Any] = {"id": None}
    categorias: dict[int, str] = {}
    seleccion: dict[str, Any] = {"id": None}
    imagen_pendiente: dict[str, Any] = {}
    lectura_imagen: dict[str, Any] = {
        "activa": False,
        "evento": asyncio.Event(),
    }

    with ui.row().classes("db-forma__filtros w-full"):
        busqueda = campo_orquidea("Buscar producto", classes="db-campo")
        sector = selector_orquidea(
            "Sector",
            {"": "Todos", **SECTORES_ADMIN},
            value="",
            buscar=False,
            classes="db-campo",
        )
        stock = selector_orquidea(
            "Stock", OPCIONES_STOCK, value="", buscar=False, classes="db-campo"
        )
        categoria_filtro = selector_orquidea(
            "Categoría", {}, buscar=True, classes="db-campo"
        )
        boton_orquidea("Buscar", lambda: cargar())

    with ui.element("section").classes("db-forma w-full"):
        ui.label("Alta y edición de productos").classes("acetato-titulo-seccion")
        with ui.element("section").classes("db-forma__seccion w-full"):
            ui.label("Datos del producto").classes("db-forma__titulo")
            ui.label("Nombre, código y presentación de la ficha.").classes(
                "db-forma__ayuda"
            )
            with ui.element("div").classes("db-forma__rejilla w-full"):
                with ui.element("div").classes("db-campo db-col-4"):
                    nombre = campo_orquidea("Nombre", classes="w-full")
                with ui.element("div").classes("db-campo db-col-4"):
                    sku = campo_orquidea("SKU", classes="w-full")
                with ui.element("div").classes("db-campo db-col-4"):
                    categoria_form = selector_orquidea(
                        "Categoría del producto", {}, buscar=True, classes="w-full"
                    )
                with ui.element("div").classes("db-campo db-col-6"):
                    codigo = campo_orquidea("Código de barras", classes="w-full")
                with ui.element("div").classes("db-campo db-col-6"):
                    descripcion = campo_orquidea("Descripción corta", classes="w-full")
                with ui.element("div").classes("db-campo db-col-4"):
                    marca = campo_orquidea("Marca", classes="w-full")
                with ui.element("div").classes("db-campo db-col-4"):
                    presentacion = campo_orquidea("Presentación", classes="w-full")
                with ui.element("div").classes("db-campo db-col-4"):
                    unidades = numero_orquidea(
                        "Unidades por caja", value=1, classes="w-full"
                    )
        with ui.element("section").classes("db-forma__seccion w-full"):
            ui.label("Precios e existencias").classes("db-forma__titulo")
            ui.label("La categoría define el sector donde se ve el producto.").classes(
                "db-forma__ayuda"
            )
            with ui.element("div").classes("db-forma__rejilla w-full"):
                with ui.element("div").classes("db-campo db-col-3"):
                    precio_caja = numero_orquidea(
                        "Precio por caja", moneda=True, classes="w-full"
                    )
                with ui.element("div").classes("db-campo db-col-3"):
                    precio_unidad = numero_orquidea(
                        "Precio por unidad", moneda=True, classes="w-full"
                    )
                with ui.element("div").classes("db-campo db-col-3"):
                    precio_media = numero_orquidea(
                        "Precio media caja", moneda=True, classes="w-full"
                    )
                with ui.element("div").classes("db-campo db-col-3"):
                    descuento = numero_orquidea(
                        "Descuento %",
                        value=0,
                        min=0,
                        max=90,
                        precision=2,
                        classes="w-full",
                    )
                with ui.element("div").classes("db-campo db-col-6"):
                    existencias = numero_orquidea("Existencias", classes="w-full")
                with ui.element("div").classes("db-campo db-col-6"):
                    ui.label("Imagen del producto").classes("db-campo__etiqueta")
                    ui.upload(
                        auto_upload=True,
                        max_file_size=5 * 1024 * 1024,
                        max_files=1,
                        on_upload=lambda event: recibir_imagen(event),
                        on_rejected=lambda event: rechazar_imagen(event),
                    ).classes("orq-campo w-full")
                    vista_imagen = ui.label("PNG, JPG o WEBP · hasta 5 MB").classes(
                        "db-campo__ayuda"
                    )
                    previsualizacion = ui.image().classes(
                        "hidden w-24 h-24 object-cover rounded border"
                    )
                    imagen_guardada = ui.image().classes(
                        "hidden w-24 h-24 object-cover rounded border"
                    )
                    _etiquetar_subida()
        auditoria = ui.label("").classes("db-forma__nota")
        with ui.row().classes("db-forma__acciones w-full"):
            boton_orquidea("Guardar producto", lambda: guardar())
            boton_orquidea("Cambiar imagen", lambda: cambiar_imagen(), variante="secundario")
            boton_orquidea(
                "Nuevo producto", lambda: limpiar_formulario(), variante="secundario"
            )

    def ver_producto(fila: dict[str, Any]) -> None:
        vista_zone.clear()
        if not fila:
            return
        with vista_zone, panel_vidrio(titulo="Vista previa de la ficha"):
            ficha_producto(dict(fila), gestion=True)

    def desactivar_producto(producto_id: Any, _fila: dict[str, Any]) -> None:
        cambiar_estado_producto(api, int(producto_id), False)
        cargar()

    acciones_productos = AccionesFila(
        nombre="producto",
        ver=lambda _id, fila: ver_producto(fila),
        actualizar=lambda producto_id, _fila: editar(producto_id),
        eliminar=desactivar_producto,
        etiqueta_eliminar="Desactivar",
        mensaje_confirmar=(
            "El producto conserva su historial, pero deja de estar disponible. "
            "¿Confirmas la baja?"
        ),
        mensaje_eliminado="Producto desactivado.",
    )
    acciones_productos.crear_barra()
    tabla_zone = ui.column().classes("w-full")
    with tabla_zone:
        estado_cargando(3)
    vista_zone = ui.column().classes("w-full acetato-vista-previa")

    def cargar_categorias() -> None:
        try:
            respuesta = listar_categorias(api, {"limite": LIMITE})
        except Exception:
            return
        items = list(respuesta.get("items") or [])
        categorias.clear()
        categorias.update({int(item["id"]): str(item.get("nombre") or "") for item in items})
        categoria_form.options = categorias
        categoria_form.update()
        categoria_filtro.options = {"": "Todas", **categorias}
        categoria_filtro.update()

    def cargar() -> None:
        mensajes.clear()
        filtros: dict[str, Any] = {"limite": LIMITE}
        if str(busqueda.value or "").strip():
            filtros["busqueda"] = str(busqueda.value).strip()
        if sector.value:
            filtros["sector"] = sector.value
        if categoria_filtro.value:
            filtros["categoria_id"] = categoria_filtro.value
        try:
            respuesta = listar_productos(api, filtros)
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos cargar los productos. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        items = filtrar_stock(
            list(respuesta.get("items") or []), str(stock.value or "")
        )
        tabla_zone.clear()
        with tabla_zone:
            tabla_admin(
                list(COLUMNAS_PRODUCTOS),
                _filas_productos(items),
                mensaje_vacio="No hay productos con estos filtros.",
                acciones=acciones_productos,
            )
        vista_zone.clear()
        if items:
            with vista_zone, panel_vidrio(titulo="Vista previa de la ficha"):
                ficha_producto(items[0], gestion=True)
        seleccion["elegido"] = None

    def ocultar_previsualizacion() -> None:
        previsualizacion.classes("hidden")

    async def recibir_imagen(event: Any) -> None:
        archivo = event.file
        lectura_imagen["activa"] = True
        lectura_imagen["evento"].clear()
        try:
            contenido = await archivo.read()
        except Exception:
            contenido = None
        finally:
            lectura_imagen["activa"] = False
            lectura_imagen["evento"].set()
        if contenido is None:
            imagen_pendiente.clear()
            ocultar_previsualizacion()
            vista_imagen.text = "PNG, JPG o WEBP · hasta 5 MB"
            ui.notify("No pudimos leer el archivo elegido.", type="negative")
            return
        tipo = str(archivo.content_type or "application/octet-stream")
        imagen_pendiente.update(
            {
                "nombre": archivo.name,
                "contenido": contenido,
                "tipo": tipo,
            }
        )
        datos = base64.b64encode(contenido).decode("ascii")
        previsualizacion.src = f"data:{tipo};base64,{datos}"
        previsualizacion.classes(remove="hidden")
        vista_imagen.text = f"Imagen lista: {archivo.name}"

    def rechazar_imagen(_evento: Any) -> None:
        """Quasar rechazó el archivo en el navegador, antes de subirlo."""
        imagen_pendiente.clear()
        ocultar_previsualizacion()
        vista_imagen.text = "PNG, JPG o WEBP · hasta 5 MB"
        ui.notify(
            "La imagen fue rechazada: elige un solo archivo "
            "PNG, JPG o WEBP de hasta 5 MB.",
            type="warning",
        )

    def limpiar_formulario() -> None:
        editando["id"] = None
        for campo in (nombre, sku, codigo, descripcion, marca, presentacion):
            campo.value = ""
        for campo in (precio_caja, precio_unidad, precio_media, existencias):
            campo.value = None
        unidades.value = 1
        descuento.value = 0
        categoria_form.value = None
        imagen_pendiente.clear()
        ocultar_previsualizacion()
        imagen_guardada.classes("hidden")
        imagen_guardada.set_source("")
        auditoria.text = ""
        vista_imagen.text = "PNG, JPG o WEBP · hasta 5 MB"

    def editar(producto_id: Any) -> None:
        if producto_id is None:
            ui.notify("Elige un producto.", type="warning")
            return
        try:
            producto = obtener_producto(api, int(producto_id))
        except Exception:
            producto = {}
        if not producto:
            ui.notify("No encontramos ese producto.", type="warning")
            return
        editando["id"] = int(producto_id)
        nombre.value = str(producto.get("nombre") or "")
        sku.value = str(producto.get("sku") or "")
        codigo.value = str(producto.get("codigo_barras") or "")
        descripcion.value = str(producto.get("descripcion_corta") or "")
        marca.value = str(producto.get("marca") or "")
        presentacion.value = str(producto.get("presentacion") or "")
        descuento.value = numero(producto.get("descuento_pct"))
        precio_caja.value = numero(producto.get("precio_caja"))
        precio_unidad.value = numero(producto.get("precio_unidad"))
        precio_media.value = (
            numero(producto.get("precio_media_caja"))
            if producto.get("precio_media_caja") is not None
            else None
        )
        existencias.value = numero(producto.get("existencias"))
        unidades.value = int(producto.get("unidades_por_caja") or 1)
        categoria_form.value = producto.get("categoria_id")
        imagen_pendiente.clear()
        ocultar_previsualizacion()
        imagen_actual = str(producto.get("imagen") or "")
        if imagen_actual:
            imagen_guardada.set_source(imagen_actual)
            imagen_guardada.classes(remove="hidden")
            vista_imagen.text = "Imagen actual: selecciona un archivo para reemplazarla"
        else:
            imagen_guardada.classes("hidden")
            imagen_guardada.set_source("")
            vista_imagen.text = "PNG, JPG o WEBP · hasta 5 MB"
        auditoria.text = (
            "Creado: "
            + fecha_hora(producto.get("fecha_creacion"))
            + " · Actualizado: "
            + fecha_hora(producto.get("fecha_actualizacion"))
        )

    async def cambiar_imagen() -> None:
        """Actualiza solo la imagen del producto elegido, sin tocar sus datos."""
        if editando["id"] is None:
            ui.notify("Primero elige un producto y pulsa «Editar».", type="warning")
            return
        if not imagen_pendiente:
            ui.notify("Elige una imagen PNG, JPG o WEBP.", type="warning")
            return
        if lectura_imagen["activa"]:
            try:
                await asyncio.wait_for(lectura_imagen["evento"].wait(), timeout=15)
            except asyncio.TimeoutError:
                ui.notify("La imagen todavía se está leyendo.", type="warning")
                return
        try:
            await asyncio.to_thread(
                guardar_imagen_producto,
                api,
                int(editando["id"]),
                str(imagen_pendiente["nombre"]),
                bytes(imagen_pendiente["contenido"]),
                str(imagen_pendiente["tipo"] or "application/octet-stream"),
            )
        except Exception as error:
            mostrar_error(mensajes, error)
            return
        ui.notify(f"Imagen actualizada: {fecha_hora(datetime.now(timezone.utc))}.")
        imagen_pendiente.clear()
        ocultar_previsualizacion()
        editar(editando["id"])

    async def guardar() -> None:
        mensajes.clear()
        if lectura_imagen["activa"]:
            try:
                await asyncio.wait_for(
                    lectura_imagen["evento"].wait(), timeout=15
                )
            except asyncio.TimeoutError:
                ui.notify(
                    "La imagen todavía se está leyendo; "
                    "inténtalo de nuevo en unos segundos.",
                    type="warning",
                )
                return
        if not nombre.value or not sku.value:
            ui.notify("Completa el nombre y el SKU.", type="warning")
            return
        if not categoria_form.value:
            ui.notify("Elige la categoría del producto.", type="warning")
            return
        datos: dict[str, Any] = {
            "categoria_id": int(categoria_form.value),
            "nombre": str(nombre.value),
            "sku": str(sku.value),
            "codigo_barras": str(codigo.value or "") or None,
            "descripcion_corta": str(descripcion.value or "") or None,
            "marca": str(marca.value or "").strip() or None,
            "presentacion": str(presentacion.value or "").strip() or None,
            "descuento_pct": _decimal(descuento.value),
            "precio_caja": _decimal(precio_caja.value),
            "precio_unidad": _decimal(precio_unidad.value),
            "precio_media_caja": (
                _decimal(precio_media.value)
                if precio_media.value not in (None, "")
                else None
            ),
            "unidades_por_caja": int(unidades.value or 1),
        }
        if editando["id"] is None:
            datos["existencias_iniciales"] = _decimal(existencias.value)
        else:
            datos["existencias"] = _decimal(existencias.value)
        try:
            producto = await asyncio.to_thread(
                guardar_producto, api, editando["id"], datos
            )
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos guardar el producto. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        ui.notify("Producto guardado.")
        editando["id"] = int(producto["id"])

        imagen_fallida = False
        if imagen_pendiente:
            try:
                await asyncio.to_thread(
                    guardar_imagen_producto,
                    api,
                    int(producto["id"]),
                    str(imagen_pendiente["nombre"]),
                    bytes(imagen_pendiente["contenido"]),
                    str(imagen_pendiente["tipo"] or "application/octet-stream"),
                )
            except ErrorApi as error:
                mostrar_error(mensajes, error)
                imagen_fallida = True
            except Exception:
                imagen_fallida = True
            if imagen_fallida:
                ui.notify(
                    "El producto se guardó, pero la imagen no. "
                    "Vuelve a pulsar «Guardar producto» para reintentar.",
                    type="warning",
                )
            else:
                ui.notify("Imagen del producto actualizada.")

        # Si la imagen falló se conserva el formulario y el id del producto:
        # el siguiente «Guardar» actualiza el producto y reintenta la subida.
        if not imagen_fallida:
            limpiar_formulario()
        cargar_categorias()
        cargar()

    cargar_categorias()
    cargar()


@ui.page("/admin/catalogo/categorias")
async def pagina_categorias_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    dashboard_admin(
        "Categorías del catálogo", ruta_activa="/admin/catalogo/categorias"
    )

    mensajes = ui.column().classes("w-full")
    editando: dict[str, Any] = {"id": None}
    with ui.row().classes("db-forma__filtros w-full"):
        busqueda = campo_orquidea("Buscar categoría", classes="db-campo")
        sector = selector_orquidea(
            "Sector",
            {"": "Todos", **SECTORES_ADMIN},
            value="",
            buscar=False,
            classes="db-campo",
        )
        boton_orquidea("Buscar", lambda: cargar())
    with ui.element("section").classes("db-forma w-full"):
        ui.label("Alta y edición de categorías").classes("acetato-titulo-seccion")
        with ui.element("section").classes("db-forma__seccion w-full"):
            ui.label("Datos de la categoría").classes("db-forma__titulo")
            ui.label("El sector define dónde se agrupa la categoría.").classes(
                "db-forma__ayuda"
            )
            with ui.element("div").classes("db-forma__rejilla w-full"):
                with ui.element("div").classes("db-campo db-col-6"):
                    nombre = campo_orquidea("Nombre", classes="w-full")
                with ui.element("div").classes("db-campo db-col-6"):
                    sector_form = selector_orquidea(
                        "Sector", SECTORES_ADMIN, buscar=False, classes="w-full"
                    )
            with ui.row().classes("db-forma__acciones w-full"):
                boton_orquidea("Guardar categoría", lambda: guardar())
                boton_orquidea(
                    "Nueva categoría", lambda: limpiar(), variante="secundario"
                )

    def ver_categoria(_id: Any, fila: dict[str, Any]) -> None:
        nombre.value = str(fila.get("nombre") or "")
        sector_form.value = fila.get("sector")
        ui.notify("Categoría cargada en el formulario.")

    def borrar_categoria(categoria_id: Any, _fila: dict[str, Any]) -> None:
        eliminar_categoria(cliente_admin(), int(categoria_id))
        limpiar()
        cargar()

    acciones_categorias = AccionesFila(
        nombre="categoría",
        genero="femenino",
        ver=ver_categoria,
        actualizar=lambda categoria_id, _fila: editar(categoria_id),
        eliminar=borrar_categoria,
        mensaje_confirmar=(
            "Solo se elimina si no tiene productos asociados. ¿Confirmas?"
        ),
        mensaje_eliminado="Categoría eliminada.",
    )
    acciones_categorias.crear_barra()
    tabla_zone = ui.column().classes("w-full")
    with tabla_zone:
        estado_cargando(3)

    def cargar() -> None:
        mensajes.clear()
        filtros: dict[str, Any] = {"limite": LIMITE}
        if str(busqueda.value or "").strip():
            filtros["busqueda"] = str(busqueda.value).strip()
        if sector.value:
            filtros["sector"] = sector.value
        try:
            respuesta = listar_categorias(cliente_admin(), filtros)
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos cargar las categorías. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        items = list(respuesta.get("items") or [])
        filas = []
        for categoria in items:
            fila = dict(categoria)
            fila["sector"] = _sector(categoria.get("sector"))
            filas.append(fila)
        tabla_zone.clear()
        with tabla_zone:
            tabla_admin(
                list(COLUMNAS_CATEGORIAS),
                filas,
                mensaje_vacio="No hay categorías con estos filtros.",
                acciones=acciones_categorias,
            )

    def limpiar() -> None:
        editando["id"] = None
        nombre.value = ""
        sector_form.value = None

    def editar(categoria_id: Any) -> None:
        if categoria_id is None:
            ui.notify("Elige una categoría.", type="warning")
            return
        try:
            respuesta = listar_categorias(cliente_admin(), {"limite": LIMITE})
        except Exception:
            ui.label("No pudimos cargar la categoría. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        categoria = next(
            (
                item
                for item in list(respuesta.get("items") or [])
                if int(item.get("id") or 0) == int(categoria_id)
            ),
            None,
        )
        if categoria is None:
            ui.notify("No encontramos esa categoría.", type="warning")
            return
        editando["id"] = int(categoria_id)
        nombre.value = str(categoria.get("nombre") or "")
        sector_form.value = categoria.get("sector")

    def guardar() -> None:
        mensajes.clear()
        if not nombre.value:
            ui.notify("Escribe el nombre de la categoría.", type="warning")
            return
        datos = {"nombre": str(nombre.value), "sector": sector_form.value or None}
        try:
            guardar_categoria(cliente_admin(), editando["id"], datos)
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos guardar la categoría. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        ui.notify("Categoría guardada.")
        limpiar()
        cargar()

    cargar()


__all__ = [
    "filtrar_stock",
    "guardar_categoria",
    "guardar_imagen_producto",
    "guardar_producto",
    "listar_categorias",
    "listar_productos",
    "pagina_catalogo_admin",
    "pagina_categorias_admin",
]
