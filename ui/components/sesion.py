"""Cabecera única ACETATO: un talonario flotante, un dock y un índice."""

from functools import lru_cache
from html import escape
from typing import Any

from nicegui import ui

from state.cliente_api import ClienteApi

MARCA = """
<svg viewBox="0 0 48 48" role="img" aria-label="Pétalo">
  <path d="M24 42C24 31 14 27 10 19 6 11 13 5 24 13 35 5 42 11 38 19 34 27 24 31 24 42Z"
        fill="none" stroke="var(--acetato-tinta)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M24 42V20m0 8-9-6m9 6 9-6" fill="none" stroke="var(--acetato-fucsia)" stroke-width="2" stroke-linecap="round"/>
</svg>
"""

SECCIONES_NEGOCIO = (
    (
        "Operación",
        (
            ("Talonario", "/facturacion/nueva"),
            ("Emitidas", "/facturacion/historial"),
            ("Por facturar", "/pedidos/por-facturar"),
            ("Nuevo pedido", "/pedidos/formulario"),
        ),
    ),
    (
        "Catálogo e inventario",
        (
            ("Productos", "/catalogo"),
            ("Carrito", "/carrito"),
        ),
    ),
    (
        "Consultar",
        (
            ("Verificación", "/verificar"),
            ("Datos del negocio", "/configuracion"),
        ),
    ),
)

SECCIONES_ADMIN = (
    ("Panel", (("Panel", "/admin/panel"),)),
    (
        "Facturación",
        (
            ("Emitir factura", "/facturacion/nueva"),
            ("Historial", "/facturacion/historial"),
        ),
    ),
    (
        "Catálogo",
        (
            ("Productos", "/admin/catalogo"),
            ("Categorías", "/admin/catalogo/categorias"),
        ),
    ),
    ("Inventario", (("Inventario", "/admin/inventario"),)),
    (
        "Pedidos",
        (
            ("Por facturar", "/admin/pedidos/por-facturar"),
            ("Todos", "/admin/pedidos"),
        ),
    ),
    ("Empresas", (("Empresas", "/admin/empresas"),)),
    (
        "ML",
        (
            ("Resumen", "/admin/ml"),
            ("Anomalías", "/admin/ml/anomalias"),
            ("Pronóstico", "/admin/ml/pronostico"),
            ("Recomendaciones", "/admin/ml/recomendaciones"),
            ("Asistente", "/admin/ml/asistente"),
        ),
    ),
    (
        "Consultar",
        (
            ("Verificar factura", "/verificar"),
            ("Auditoría", "/admin/auditoria"),
        ),
    ),
    ("Negocio", (("Configuración", "/configuracion"),)),
)

SECCIONES_PORTAL = (
    (
        "Mi portal",
        (
            ("Inicio", "/portal/inicio"),
            ("Catálogo", "/portal/catalogo"),
            ("Carrito", "/portal/carrito"),
        ),
    ),
    (
        "Mis compras",
        (
            ("Pedidos", "/portal/pedidos"),
            ("Facturas", "/portal/facturas"),
            ("Mi cuenta", "/portal/mi-cuenta"),
        ),
    ),
    (
        "Análisis",
        (
            ("✦ Recomendaciones", "/portal/recomendaciones"),
            ("↗ Pronóstico", "/portal/pronostico"),
            ("◇ Asistente", "/portal/asistente"),
        ),
    ),
)

GRUPOS_ADMIN = frozenset(
    {"Facturación", "Catálogo", "Pedidos", "ML", "Consultar", "Negocio"}
)
DIRECTAS_ADMIN = frozenset(
    seccion for seccion, _ in SECCIONES_ADMIN if seccion not in GRUPOS_ADMIN
)
RUTAS_ADMIN = {ruta for _, enlaces in SECCIONES_ADMIN for _, ruta in enlaces} | {
    "/admin"
}
RUTAS_PORTAL = {ruta for _, enlaces in SECCIONES_PORTAL for _, ruta in enlaces}

RUTA_SECCION_NEGOCIO = {
    ruta: seccion for seccion, enlaces in SECCIONES_NEGOCIO for _, ruta in enlaces
}
RUTA_SECCION_NEGOCIO.update(
    {
        "/facturacion/detalle": "Operación",
        "/pedidos/detalle": "Operación",
        "/pedidos/convertir-a-factura": "Operación",
        "/pedidos/exitoso": "Operación",
    }
)

ACCION_EMITIR = (
    '<a class="orq-boton orq-boton--primario orq-accion-emitir" '
    'href="/facturacion/nueva">Emitir factura</a>'
)
ACCION_PEDIDO = (
    '<a class="orq-boton orq-boton--primario orq-accion-emitir" '
    'href="/portal/catalogo">Hacer pedido</a>'
)
ACCION_SALIR = (
    '<a class="orq-boton orq-boton--texto orq-accion-salir" '
    'href="/logout">Cerrar sesión</a>'
)
ENLACE_SALIR = ('Cerrar sesión', '/logout')


@lru_cache(maxsize=1)
def datos_negocio() -> dict[str, str]:
    """Nombre y RUC guardados, sin exponer rutas ni datos técnicos."""
    try:
        datos = ClienteApi(timeout=2).get("/api/v1/configuracion")
    except Exception:
        return {}
    if not isinstance(datos, dict):
        return {}
    return {
        "nombre": str(datos.get("empresa_nombre") or "").strip(),
        "ruc": str(datos.get("empresa_ruc") or "").strip(),
    }


def nombre_negocio() -> str:
    return datos_negocio().get("nombre", "")


def rol_actual() -> str:
    """Rol de la pestaña; falla en silencio durante el primer render."""
    try:
        from state import auth

        return str(auth.datos_usuario().get("rol") or "")
    except Exception:
        return ""


def secciones_activas() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    """Cada cuenta ve su menú, pero todos usan la misma cabecera."""
    if rol_actual() == "admin":
        return SECCIONES_ADMIN
    if rol_actual() == "empresa":
        return SECCIONES_PORTAL
    return SECCIONES_NEGOCIO


def ruta_seccion(secciones: Any, activa: str) -> str:
    for seccion, enlaces in secciones:
        if any(ruta == activa for _, ruta in enlaces):
            return seccion
    return ""


def petalo() -> str:
    """El pétalo de siempre, con los colores tomados de los tokens."""
    return f'<span class="orq-petala">{MARCA}</span>'


def marca(href: str = "/", etiqueta: str = "Ir al inicio", nombre: str = "") -> str:
    """Bloque de marca. La empresa se muestra en el menú de usuario."""
    return (
        f'<a class="orq-marca acetato-marca" href="{escape(href, quote=True)}" '
        f'aria-label="{escape(etiqueta, quote=True)}">'
        f"{petalo()}"
        '<span class="orq-nombre-marca">ACETATO</span></a>'
    )


def destino_sesion(respuesta: dict[str, Any]) -> str:
    """La cuenta admin entra al panel; la empresa, a su portal."""
    if respuesta.get("debe_cambiar_clave"):
        return "/portal/cambiar-clave"
    return "/admin/panel" if respuesta.get("rol") == "admin" else "/portal/inicio"


def _contador_carrito() -> str:
    return (
        '<span class="orq-contador-carrito acetato-contador" data-orq-contador '
        'aria-label="Productos en el carrito"></span>'
    )


def _identificador(prefijo: str, seccion: str) -> str:
    return prefijo + "-" + seccion.lower().replace("ó", "o").replace(" ", "-")


def _enlaces_de(secciones: Any, nombres: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    return tuple(
        enlace
        for seccion, enlaces in secciones
        if seccion in nombres
        for enlace in enlaces
    )


def _grupos_visibles(
    secciones: Any, directas: Any = ()
) -> tuple[tuple[str, tuple[tuple[str, str], ...], bool, bool], ...]:
    """(etiqueta, enlaces, es_directo, es_secundario) para el talonario."""
    if tuple(secciones) == SECCIONES_ADMIN:
        return (
            ("Panel", _enlaces_de(secciones, ("Panel",)), True, False),
            ("Operación", _enlaces_de(secciones, ("Facturación", "Pedidos", "Negocio")), False, False),
            ("Catálogo e inventario", _enlaces_de(secciones, ("Catálogo", "Inventario")), False, False),
            ("Empresas", _enlaces_de(secciones, ("Empresas",)), True, False),
            ("ML", _enlaces_de(secciones, ("ML",)), False, False),
            ("Auditoría", _enlaces_de(secciones, ("Consultar",)), False, True),
        )
    if tuple(secciones) == SECCIONES_PORTAL:
        # Tres grupos, como en administración: evitar nueve enlaces seguidos
        # pegados en la barra superior.
        return tuple((seccion, enlaces, False, False) for seccion, enlaces in secciones)
    return tuple(
        (seccion, enlaces, seccion in directas, False)
        for seccion, enlaces in secciones
    )


def navegacion_html(
    secciones: Any,
    activa: str,
    *,
    prefijo: str,
    directas: Any = (),
    contador: Any = (),
) -> str:
    partes = []
    for seccion, enlaces, es_directa, es_secundaria in _grupos_visibles(
        secciones, directas
    ):
        secundaria = " acetato-pestana--secundaria" if es_secundaria else ""
        if es_directa and len(enlaces) == 1:
            texto, ruta = enlaces[0]
            es_activa = ruta == activa
            clases = "orq-menu-boton orq-admin-enlace acetato-pestana" + secundaria
            if es_activa:
                clases += " orq-activo --activa"
            partes.append(
                f'<a class="{clases}" href="{escape(ruta, quote=True)}" '
                f'aria-current="{"page" if es_activa else "false"}">'
                f"{escape(texto)}{_contador_carrito() if ruta in contador else ''}</a>"
            )
            continue

        clases_boton = "orq-menu-boton acetato-pestana" + secundaria
        if ruta_seccion(((seccion, enlaces),), activa):
            clases_boton += " orq-activo --activa"
        identificador = _identificador(prefijo, seccion)
        submenus = []
        for texto, ruta in enlaces:
            clases = "orq-subenlace"
            if ruta == activa:
                clases += " orq-activo"
            extra = _contador_carrito() if ruta in contador else ""
            submenus.append(
                f'<a class="{clases}" href="{escape(ruta, quote=True)}">'
                f"{escape(texto)}{extra}</a>"
            )
        partes.append(
            f'<div class="orq-grupo acetato-grupo">'
            f'<button type="button" class="{clases_boton}" aria-haspopup="true" '
            f'aria-expanded="false" aria-controls="{escape(identificador, quote=True)}">'
            f"{escape(seccion)}</button>"
            f'<div class="orq-submenu acetato-submenu" id="{escape(identificador, quote=True)}" hidden>'
            f"{''.join(submenus)}</div></div>"
        )
    return "".join(partes)


def enlaces_moviles_html(
    secciones: Any, activa: str, *, contador: Any = ()
) -> str:
    partes = []
    for seccion, enlaces in secciones:
        for texto, ruta in enlaces:
            clases = "orq-cajon-enlace"
            if ruta == activa:
                clases += " orq-activo"
            extra = _contador_carrito() if ruta in contador else ""
            partes.append(
                f'<a class="{clases}" href="{escape(ruta, quote=True)}">'
                f"<span>{escape(texto)}{extra}</span>"
                f"<small>{escape(seccion)}</small></a>"
            )
    return "".join(partes)


def _mas_html(
    secciones: Any, activa: str, contador: Any = (), *, prefijo: str = "orq-seccion"
) -> str:
    secundarios = [
        (texto, ruta, seccion)
        for seccion, enlaces, _, es_secundaria in _grupos_visibles(secciones)
        if es_secundaria
        for texto, ruta in enlaces
    ]
    if not secundarios:
        return ""
    identificador = prefijo + "-mas-lamina"
    entradas = "".join(
        f'<a href="{escape(ruta, quote=True)}">'
        f"{escape(texto)}{_contador_carrito() if ruta in contador else ''}</a>"
        for texto, ruta, _ in secundarios
    )
    return (
        '<div class="acetato-mas">'
        '<button type="button" class="acetato-pestana acetato-pestana--secundaria" '
        f'aria-expanded="false" aria-controls="{escape(identificador, quote=True)}" '
        'aria-label="Más secciones">Más</button>'
        f'<div class="acetato-mas-lamina" id="{escape(identificador, quote=True)}" hidden>'
        f"{entradas}</div></div>"
    )


def _dock_html(secciones: Any, activa: str, contador: Any = ()) -> str:
    if tuple(secciones) == SECCIONES_PORTAL:
        fijas = (("Inicio", "/portal/inicio"), ("Catálogo", "/portal/catalogo"),
                 ("Carrito", "/portal/carrito"), ("Pedidos", "/portal/pedidos"))
        extras = (
            ("Facturas", "/portal/facturas"),
            ("Mi cuenta", "/portal/mi-cuenta"),
            ("Recomendaciones", "/portal/recomendaciones"),
            ("Pronóstico", "/portal/pronostico"),
            ("Asistente", "/portal/asistente"),
            ENLACE_SALIR,
        )
    elif tuple(secciones) == SECCIONES_ADMIN:
        fijas = (("Panel", "/admin/panel"), ("Catálogo", "/admin/catalogo"),
                 ("Pedidos", "/admin/pedidos"), ("Empresas", "/admin/empresas"))
        extras = (("Por facturar", "/admin/pedidos/por-facturar"),
                  ("Inventario", "/admin/inventario"),
                  ("Auditoría", "/admin/auditoria"),
                  ("ML", "/admin/ml"),
                  ("Configuración", "/configuracion"),
                  ENLACE_SALIR)
    else:
        fijas = (("Inicio", "/"), ("Catálogo", "/catalogo"),
                 ("Carrito", "/carrito"), ("Pedidos", "/pedidos/formulario"))
        extras = (("Emitir factura", "/facturacion/nueva"),
                  ("Verificación", "/verificar"),
                  ("Datos del negocio", "/configuracion"))

    def opcion(texto: str, ruta: str) -> str:
        es_activa = ruta == activa
        clase = "acetato-dock-opcion" + (" --activa" if es_activa else "")
        actual = ' aria-current="page"' if es_activa else ""
        extra = _contador_carrito() if ruta in contador else ""
        return (
            f'<a class="{clase}" href="{escape(ruta, quote=True)}"{actual}>'
            f"<span>{escape(texto)}</span>{extra}</a>"
        )

    entradas = "".join(opcion(texto, ruta) for texto, ruta in fijas)
    lamina = "".join(opcion(texto, ruta) for texto, ruta in extras)
    entradas += (
        '<button type="button" class="acetato-dock-opcion acetato-dock-mas" '
        'aria-expanded="false" aria-controls="acetato-dock-mas-panel" '
        'aria-label="Más secciones"><span>Más</span></button>'
        '<div class="acetato-dock-mas-lamina" id="acetato-dock-mas-panel" hidden>'
        f"{lamina}</div>"
        '<span class="acetato-dock-faja acetato-faja" aria-hidden="true"></span>'
    )
    return entradas


def _indice_html(secciones: Any, *, nombre: str = "") -> str:
    entradas = []
    for seccion, enlaces in secciones:
        for texto, ruta in enlaces:
            entradas.append(
                f'<a class="acetato-indice-opcion" href="{escape(ruta, quote=True)}">'
                f"<span>{escape(texto)}</span><small>{escape(seccion)}</small></a>"
            )
    if nombre:
        entradas.append(
            '<a class="acetato-indice-opcion" href="/portal/mi-cuenta">'
            f"<span>Mi cuenta</span><small>{escape(nombre)}</small></a>"
        )
        entradas.append(
            '<a class="acetato-indice-opcion" href="/logout">'
            "<span>Cerrar sesión</span><small>Salir de la cuenta</small></a>"
        )
    return (
        '<div class="acetato-indice" data-acetato-indice role="dialog" '
        'aria-label="Índice de secciones">'
        '<input class="acetato-indice-entrada" type="search" '
        'placeholder="Busca una sección" aria-label="Busca una sección">'
        f"{''.join(entradas)}</div>"
    )


def _usuario_html(nombre: str, *, administrador: bool = False) -> str:
    destino = "/admin/panel" if administrador else "/portal/mi-cuenta"
    etiqueta = "Panel" if administrador else "Mi cuenta"
    texto = nombre.strip() or etiqueta
    return (
        '<div class="acetato-usuario">'
        '<button type="button" class="acetato-usuario-boton" aria-expanded="false" '
        f'aria-label="Menú de {escape(texto, quote=True)}">{escape(texto)}</button>'
        '<div class="acetato-usuario-lamina" hidden>'
        f'<a href="{destino}">{etiqueta}</a>'
        '<a href="/logout">Cerrar sesión</a></div></div>'
    )


def cabecera_html(
    secciones: Any,
    activa: str,
    *,
    href: str,
    etiqueta: str,
    nombre: str = "",
    aria_nav: str = "Secciones",
    aria_cajon: str = "Menú",
    accion: str = "",
    directas: Any = (),
    contador: Any = (),
    prefijo: str = "orq-seccion",
) -> str:
    """Un solo talonario flotante; el dock y el índice son sus otras vistas."""
    return (
        '<div class="orq-header-inner acetato-barra-inner">'
        + marca(href, etiqueta, nombre)
        + f'<nav class="orq-nav-escritorio acetato-pestanas" aria-label="{escape(aria_nav, quote=True)}">'
        + navegacion_html(
            secciones, activa, prefijo=prefijo, directas=directas, contador=contador
        )
        + "</nav>"
        + _mas_html(secciones, activa, contador, prefijo=prefijo)
        + '<div class="orq-header-acciones acetato-acciones">'
        + accion
        + '<button type="button" class="acetato-indice-boton" '
        'data-acetato-indice-abrir aria-expanded="false" '
        'aria-label="Abrir el índice">Índice <kbd>Ctrl K</kbd></button>'
        + _usuario_html(nombre, administrador=href.startswith("/admin"))
        + '<button type="button" class="orq-hamburguesa" aria-expanded="false" '
        'aria-controls="orq-cajon" aria-label="Abrir menú" hidden>'
        '<span aria-hidden="true">☰</span></button>'
        + "</div></div>"
        + f'<nav class="orq-cajon" id="orq-cajon" hidden aria-label="{escape(aria_cajon, quote=True)}">'
        + enlaces_moviles_html(secciones, activa, contador=contador)
        + "</nav>"
        + f'<nav class="acetato-dock" aria-label="{escape(aria_nav, quote=True)}">'
        + _dock_html(secciones, activa, contador)
        + "</nav>"
        + _indice_html(secciones, nombre=nombre)
    )


def cabecera_publica() -> None:
    """Marca mínima para las vistas sin sesión."""
    ui.html(
        '<div class="orq-header-inner acetato-barra-inner">' f"{marca()}</div>",
        sanitize=False,
    ).classes("acetato-barra orq-header-fijo w-full")


__all__ = [
    "ACCION_EMITIR",
    "ACCION_PEDIDO",
    "ACCION_SALIR",
    "DIRECTAS_ADMIN",
    "ENLACE_SALIR",
    "GRUPOS_ADMIN",
    "RUTA_SECCION_NEGOCIO",
    "RUTAS_ADMIN",
    "RUTAS_PORTAL",
    "SECCIONES_ADMIN",
    "SECCIONES_NEGOCIO",
    "SECCIONES_PORTAL",
    "cabecera_html",
    "cabecera_publica",
    "datos_negocio",
    "destino_sesion",
    "enlaces_moviles_html",
    "marca",
    "navegacion_html",
    "nombre_negocio",
    "petalo",
    "rol_actual",
    "ruta_seccion",
    "secciones_activas",
]
