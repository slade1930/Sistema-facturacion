"""Selectores dependientes y tarjetas locales de las pantallas de ML.

El catálogo de ``/api/v1/ml/opciones`` ya llega filtrado por rol: en el portal
solo aparecen los productos que esa empresa ha pedido y en administración todo
el catálogo activo con existencias. Acá solo se arma la interfaz: nunca se
inventan categorías, productos ni sugerencias.
"""

from typing import Any
from urllib.parse import quote

from nicegui import ui

from components.acetato import estado_vacio
from components.forms import selector_orquidea
from components.ml import texto_seguro

TODOS_PRODUCTOS = "__todos_productos_categoria__"
NUEVA_EMPRESA = "nueva:"
SIN_DATOS_PRODUCTO = "Aún no hay suficientes datos para este producto"

RAZONES = {
    "mas vendidos": "Muy pedido en la plataforma",
    "reglas": "Basado en patrones de compra",
    "sector": "Lo piden empresas de tu sector",
    "historial": "Basado en tus pedidos anteriores",
    "historial propio": "Basado en tus pedidos anteriores",
    "global": "Muy pedido en la plataforma",
    "catalogo": "Producto destacado del catálogo",
    "autoencoder": "Basado en tus pedidos anteriores",
}

ORIGENES = {
    "sector": "Sector",
    "global": "Global",
    "mas vendidos": "Global",
    "catalogo": "Global",
    "reglas": "Historial propio",
    "historial": "Historial propio",
    "historial propio": "Historial propio",
    "autoencoder": "Historial propio",
}


def consultar_opciones(api: Any) -> Any:
    """Catálogos ya filtrados por el backend según la sesión."""
    return api.get("/api/v1/ml/opciones")


def items_de(respuesta: Any, clave: str) -> list[dict[str, Any]]:
    if not isinstance(respuesta, dict):
        return []
    return [
        item
        for item in (respuesta.get(clave) or [])
        if isinstance(item, dict)
    ]


def id_de(valor: Any) -> int | None:
    texto = str(valor or "").strip()
    return int(texto) if texto.isdigit() else None


def _clave_texto(valor: Any) -> str:
    return " ".join(str(valor or "").replace("_", " ").replace("-", " ").split()).lower()


def _sin_existencias(valor: Any) -> bool:
    if valor is None:
        return False
    try:
        return float(valor) <= 0
    except (TypeError, ValueError):
        return False


def preparar_opciones(respuesta: Any) -> dict[str, Any]:
    """Normaliza la respuesta y descarta lo que no se puede mostrar."""
    preparadas: dict[str, Any] = {
        "categorias": [],
        "productos": [],
        "empresas": [],
    }
    vistas: set[int] = set()
    for categoria in items_de(respuesta, "categorias"):
        categoria_id = id_de(categoria.get("id"))
        if categoria_id is None or categoria_id in vistas:
            continue
        vistas.add(categoria_id)
        preparadas["categorias"].append(
            {
                "id": categoria_id,
                "nombre": texto_seguro(categoria.get("nombre"), "Sin categoría"),
            }
        )

    vistas = set()
    for producto in items_de(respuesta, "productos"):
        producto_id = id_de(producto.get("id"))
        if producto_id is None or producto_id in vistas:
            continue
        if producto.get("estado_activo") is False or producto.get("activo") is False:
            continue
        if any(
            _sin_existencias(producto.get(clave))
            for clave in ("existencias", "stock")
        ):
            continue
        vistas.add(producto_id)
        preparadas["productos"].append(
            {
                "id": producto_id,
                "nombre": texto_seguro(producto.get("nombre"), "Producto"),
                "categoria_id": id_de(producto.get("categoria_id")),
                "categoria": texto_seguro(producto.get("categoria"), ""),
                "imagen": texto_seguro(producto.get("imagen"), ""),
            }
        )

    vistas = set()
    for empresa in items_de(respuesta, "empresas"):
        empresa_id = id_de(empresa.get("id"))
        if empresa_id is None or empresa_id in vistas:
            continue
        vistas.add(empresa_id)
        preparadas["empresas"].append(
            {
                "id": empresa_id,
                "nombre": texto_seguro(empresa.get("nombre"), "Empresa"),
                "sector": texto_seguro(empresa.get("sector"), ""),
            }
        )
    return preparadas


def opciones_categorias(preparadas: dict[str, Any]) -> dict[int, str]:
    return {item["id"]: item["nombre"] for item in preparadas["categorias"]}


def opciones_productos(
    preparadas: dict[str, Any], categoria_id: int | None
) -> dict[str, str]:
    """Productos de una categoría, con la opción de no filtrar por producto."""
    opciones: dict[str, str] = {
        TODOS_PRODUCTOS: "Todos los productos de la categoría"
    }
    for producto in preparadas["productos"]:
        if producto["categoria_id"] == categoria_id:
            opciones[str(producto["id"])] = producto["nombre"]
    return opciones


def producto_id_de(valor: Any) -> int | None:
    if valor is None or str(valor).strip() in {"", TODOS_PRODUCTOS}:
        return None
    return id_de(valor)


def selector_categoria_producto(
    *,
    etiqueta_categoria: str = "Categoría",
    etiqueta_producto: str = "Producto",
) -> dict[str, Any]:
    """Par de selectores dependientes, sin IDs escritos a mano.

    El selector de productos se recalcula desde el catálogo ya descargado cuando
    cambia la categoría; no hace falta otra llamada al backend.
    """
    estado: dict[str, Any] = {"categorias": [], "productos": []}

    def al_cambiar_categoria(_: Any = None) -> None:
        categoria_id = id_de(estado["selector_categoria"].value)
        estado["selector_producto"].set_options(
            opciones_productos(estado, categoria_id), value=TODOS_PRODUCTOS
        )

    estado["selector_categoria"] = selector_orquidea(
        etiqueta_categoria, {}, value=None, on_change=al_cambiar_categoria
    )
    estado["selector_producto"] = selector_orquidea(
        etiqueta_producto,
        opciones_productos(estado, None),
        value=TODOS_PRODUCTOS,
    )

    def aplicar(preparadas: dict[str, Any]) -> None:
        estado["categorias"] = preparadas["categorias"]
        estado["productos"] = preparadas["productos"]
        estado["selector_categoria"].set_options(
            opciones_categorias(preparadas),
            value=next(iter(opciones_categorias(preparadas)), None),
        )
        al_cambiar_categoria()

    def seleccion() -> tuple[int | None, int | None]:
        return (
            id_de(estado["selector_categoria"].value),
            producto_id_de(estado["selector_producto"].value),
        )

    def etiqueta_producto_seleccionado() -> str:
        _, producto_id = seleccion()
        if producto_id is None:
            return "Todos los productos de la categoría"
        return next(
            (
                producto["nombre"]
                for producto in estado["productos"]
                if producto["id"] == producto_id
            ),
            f"Producto #{producto_id}",
        )

    estado["aplicar"] = aplicar
    estado["seleccion"] = seleccion
    estado["etiqueta_producto"] = etiqueta_producto_seleccionado
    return estado


def opciones_empresas(
    preparadas: dict[str, Any], sectores: dict[str, str] | None = None
) -> dict[str, str]:
    """Empresas reales más las opciones sintéticas para arranque en frío."""
    catalogo_sectores = dict(sectores or {})
    opciones: dict[str, str] = {"": "Todas las empresas"}
    for empresa in preparadas["empresas"]:
        opciones[str(empresa["id"])] = empresa["nombre"]
        sector = str(empresa.get("sector") or "").strip()
        if sector and sector not in catalogo_sectores:
            catalogo_sectores[sector] = sector
    for clave, etiqueta in catalogo_sectores.items():
        opciones[f"{NUEVA_EMPRESA}{clave}"] = (
            f"Empresa nueva de sector: {etiqueta}"
        )
    return opciones


def parametros_empresa(valor: Any) -> dict[str, Any]:
    """Una empresa nueva solo aporta sector; nunca un ``empresa_id`` inventado."""
    texto = str(valor or "").strip()
    if texto.startswith(NUEVA_EMPRESA):
        sector = texto[len(NUEVA_EMPRESA) :].strip()
        return {"empresa_id": None, "sector": sector}
    return {"empresa_id": id_de(texto), "sector": ""}


def opciones_excluir(preparadas: dict[str, Any]) -> dict[str, str]:
    productos = sorted(
        preparadas["productos"],
        key=lambda producto: (
            producto["categoria"],
            producto["nombre"],
            producto["id"],
        ),
    )
    return {
        str(producto["id"]): (
            f"{producto['categoria'] or 'Sin categoría'} · {producto['nombre']}"
        )
        for producto in productos
    }


def indice_productos(
    preparadas: dict[str, Any], catalogo: Any = None
) -> dict[int, dict[str, Any]]:
    """Imagen y dados del catálogo, con ``/api/v1/productos`` como respaldo."""
    indice = {
        producto["id"]: dict(producto) for producto in preparadas["productos"]
    }
    campos = (
        "nombre",
        "categoria",
        "imagen",
        "sku",
        "marca",
        "presentacion",
        "precio_caja",
        "precio_unidad",
        "descuento_pct",
    )
    for fila in items_de(catalogo, "items"):
        producto_id = id_de(fila.get("id"))
        if producto_id is None:
            continue
        producto = dict(indice.get(producto_id) or {})
        for campo in campos:
            if not producto.get(campo) and fila.get(campo) not in (None, ""):
                producto[campo] = fila[campo]
        indice[producto_id] = producto
    return indice


def url_imagen(valor: Any) -> str | None:
    texto = str(valor or "").strip()
    if not texto or ".." in texto or "\\" in texto:
        return None
    if texto.startswith(("http://", "https://", "/media/")):
        return texto
    if texto.startswith("media/"):
        nombre = texto.rsplit("/", 1)[-1]
        return f"/media/{quote(nombre)}" if nombre else None
    return None


def razon_espanol(item: dict[str, Any]) -> str:
    razon = texto_seguro(item.get("razon"), "")
    if razon:
        return razon
    fuente = _clave_texto(item.get("fuente") or item.get("origen") or "")
    if not fuente:
        return ""
    if fuente in RAZONES:
        return RAZONES[fuente]
    for clave, texto in RAZONES.items():
        if clave in fuente:
            return texto
    return "Sugerencia basada en la operación"


def origen_legible(item: dict[str, Any]) -> str:
    valor = _clave_texto(item.get("origen") or item.get("fuente") or "")
    if not valor:
        return ""
    if valor in ORIGENES:
        return ORIGENES[valor]
    for clave, texto in ORIGENES.items():
        if clave in valor:
            return texto
    # Catálogo cerrado: nunca exponer nombres internos de modelos.
    return "Historial propio"


def motivo_pronostico(
    resultado: Any, estado: Any, modelo: Any, alias: Any
) -> str:
    """Distingue el producto sin datos del resto de motivos de no disponibilidad."""
    from components.ml import motivo_no_disponible

    motivo = texto_seguro((resultado or {}).get("motivo"), "")
    normalizado = _clave_texto(motivo)
    if "producto" in normalizado and "modelo" not in normalizado:
        return SIN_DATOS_PRODUCTO
    return motivo_no_disponible(resultado, estado, modelo, alias)


def recomendaciones_admin(
    datos: dict[str, Any], catalogo: dict[int, dict[str, Any]] | None = None
) -> None:
    """Tarjetas locales: imagen, nombre, categoría, razón y origen legibles."""
    items = list(datos.get("recomendaciones") or [])
    if not items:
        items = list((datos.get("resultado") or {}).get("recomendaciones") or [])
    items = [item for item in items if isinstance(item, dict)]
    if not items:
        estado_vacio(
            "Todavía no hay recomendaciones.",
            "Prueba con otra empresa o quita productos excluidos.",
        )
        return

    indice = catalogo or {}
    with ui.element("section").classes("acetato-recomendaciones w-full"):
        for item in items[:10]:
            producto_id = id_de(item.get("producto_id") or item.get("id"))
            if producto_id is None:
                continue
            producto = dict(indice.get(producto_id) or {})
            nombre = texto_seguro(
                producto.get("nombre") or item.get("nombre"),
                f"Producto #{producto_id}",
            )
            categoria = texto_seguro(
                producto.get("categoria") or item.get("categoria"), ""
            )
            razon = razon_espanol(item)
            origen = origen_legible(item)
            with ui.element("article").classes("acetato-recomendacion w-full"):
                url = url_imagen(producto.get("imagen") or item.get("imagen"))
                if url:
                    imagen = ui.image(url).classes("acetato-ficha-imagen")
                    imagen.props["alt"] = nombre
                ui.label(nombre).classes("acetato-ficha-nombre")
                if categoria:
                    ui.label(categoria).classes("acetato-ayuda")
                if razon:
                    ui.label(razon).classes("acetato-recomendacion-razon")
                if origen:
                    ui.label(f"ⓘ Origen: {origen}").classes(
                        "acetato-recomendacion-origen"
                    )


__all__ = [
    "NUEVA_EMPRESA",
    "SIN_DATOS_PRODUCTO",
    "TODOS_PRODUCTOS",
    "consultar_opciones",
    "id_de",
    "indice_productos",
    "items_de",
    "motivo_pronostico",
    "opciones_categorias",
    "opciones_empresas",
    "opciones_excluir",
    "opciones_productos",
    "parametros_empresa",
    "preparar_opciones",
    "producto_id_de",
    "razon_espanol",
    "recomendaciones_admin",
    "selector_categoria_producto",
    "url_imagen",
]
