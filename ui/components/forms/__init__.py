import logging
import re
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from nicegui import ui

from state.cliente_api import ErrorApi

CAMPOS_AMIGABLES = {
    "cliente_nombre": "Cliente",
    "cliente_ruc": "RUC del cliente",
    "lineas": "Líneas",
    "numero_serie": "Número de serie",
    "codigo": "Código de verificación",
    "empresa_nombre": "Empresa",
    "empresa_ruc": "RUC",
    "pedido_id": "Pedido",
    "estado": "Estado",
    "cliente_id": "Cliente",
}

MENSAJES_AMIGABLES = {
    "Field required": "falta este dato",
    "List should have at least 1 item": "agrega al menos una línea",
    "none is not an allowed value": "elige una opción",
    "value is not a valid decimal": "usa un número válido",
}

REGISTRO = logging.getLogger("ui.seguridad")

MENSAJES_ESTADO = {
    400: ("No se pudo guardar", "Revisa los datos y vuelve a intentarlo."),
    401: ("Necesitas iniciar sesión", "Entra con tu empresa y tu contraseña."),
    403: ("No tienes permiso para esta acción", "Pide acceso a quien administra tu empresa."),
    404: ("No encontramos lo que buscas", "Comprueba el dato y vuelve a intentarlo."),
    409: ("Ese dato ya está en uso", "Cambia el valor e inténtalo de nuevo."),
    422: ("Revisa los datos del formulario", "Corrige lo indicado y vuelve a enviarlo."),
    500: ("No se pudo completar la acción", "Intenta de nuevo en unos momentos."),
}

MENSAJES_CODIGO = {
    "UNAUTHORIZED": MENSAJES_ESTADO[401],
    "FORBIDDEN": MENSAJES_ESTADO[403],
    "NOT_FOUND": MENSAJES_ESTADO[404],
    "CONFLICT": MENSAJES_ESTADO[409],
    "VALIDATION_ERROR": MENSAJES_ESTADO[422],
}

TECNICO = re.compile(
    r"(?i)(traceback|exception|httpx|nicegui|backend|\bapi\b|endpoint|"
    r"/api/|https?://|\{|\}|\[|\]|\bnull\b|\btrue\b|\bfalse\b|\berror\b|"
    r"\bfailed\b|\binternal\b|\bsqlalchemy\b|\bpsql\b|\bjson\b|\bnone\b)"
)

DETALLE_SEGURO = re.compile(r"^[A-ZÁÉÍÓÚÑ][^<>{}[\]\\|]{1,110}[.!?]?$")


def boton_orquidea(
    texto: str,
    on_click: Callable[[], Any] | None = None,
    *,
    variante: str = "primario",
    **kwargs: Any,
) -> Any:
    return ui.button(texto, on_click=on_click, **kwargs).classes(
        f"orq-boton orq-boton--{variante}"
    )


def boton_enlace(
    texto: str, destino: str, *, variante: str = "secundario"
) -> Any:
    return ui.link(texto, destino).classes(f"orq-boton orq-boton--{variante}")


def campo_orquidea(etiqueta: str, **kwargs: Any) -> Any:
    clases = kwargs.pop("classes", "")
    return ui.input(etiqueta, **kwargs).props("stack-label").classes(
        f"orq-campo {clases}".strip()
    )


def numero_orquidea(
    etiqueta: str, *, moneda: bool = False, **kwargs: Any
) -> Any:
    clases = kwargs.pop("classes", "")
    if moneda and "prefix" not in kwargs:
        kwargs["prefix"] = "$"
    return ui.number(label=etiqueta, **kwargs).props("stack-label").classes(
        f"orq-campo orq-campo--numero {clases}".strip()
    )


def selector_orquidea(
    etiqueta: str, opciones: list[Any] | dict[Any, str], *, buscar: bool = True, **kwargs: Any
) -> Any:
    clases = kwargs.pop("classes", "")
    selector = ui.select(
        opciones, label=etiqueta, with_input=buscar, **kwargs
    )
    return selector.props("stack-label").classes(f"orq-campo {clases}".strip())


@contextmanager
def seccion_formulario(
    titulo: str, ayuda: str | None = None, *, rejilla: bool = True
) -> Iterator[None]:
    with ui.element("section").classes("orq-seccion w-full"):
        ui.label(titulo).classes("orq-seccion-titulo")
        if ayuda:
            ui.label(ayuda).classes("orq-seccion-ayuda")
        if rejilla:
            with ui.element("div").classes("orq-rejilla w-full"):
                yield
        else:
            yield


def barra_acciones(
    principal: str,
    on_principal: Callable[[], Any] | None,
    *,
    destino_cancelar: str = "/",
    variante: str = "primario",
) -> Any:
    with ui.row().classes("orq-barra-acciones w-full") as barra:
        boton_orquidea(principal, on_principal, variante=variante)
        boton_enlace("Cancelar", destino_cancelar, variante="texto")
    return barra


def mensaje_error(texto: str) -> Any:
    return ui.label(texto).classes("orq-error")


def texto_amigable(mensaje: str) -> str:
    """Traduce un mensaje técnico a una instrucción corta y en tú."""
    texto = mensaje.strip()
    for original, traduccion in MENSAJES_AMIGABLES.items():
        if texto.startswith(original):
            return traduccion
    if not texto or TECNICO.search(texto) or texto[0].islower():
        return "revisa este dato"
    return texto


def _detalle_seguro(detalle: str) -> bool:
    """Solo se muestra al usuario un mensaje ya redactado para él."""
    texto = detalle.strip()
    return bool(DETALLE_SEGURO.fullmatch(texto) and not TECNICO.search(texto))


def mostrar_error(contenedor: Any, error: Exception) -> None:
    """Explica el fallo sin mostrar códigos, rutas ni mensajes técnicos."""
    if not isinstance(error, ErrorApi):
        REGISTRO.warning("Fallo inesperado al atender la interfaz: %s", type(error).__name__)
        with contenedor:
            mensaje_error("No se pudo completar la acción. Intenta de nuevo.")
        return

    # El detalle técnico se queda en el log del servidor, nunca en la pantalla.
    REGISTRO.warning(
        "Fallo de la operación: código=%s estado=%s detalle=%s",
        error.code,
        error.status_code,
        error.detail,
    )
    titulo, como_seguir = MENSAJES_CODIGO.get(
        str(error.code).upper(), MENSAJES_ESTADO.get(error.status_code, MENSAJES_ESTADO[500])
    )
    with contenedor:
        if _detalle_seguro(error.detail):
            mensaje_error(error.detail)
        else:
            mensaje_error(f"{titulo}. {como_seguir}")
        for detalle in error.errors:
            if not isinstance(detalle, dict):
                mensaje_error("Revisa los datos e intenta de nuevo.")
                continue
            partes = detalle.get("loc") or []
            ubicacion = ""
            if partes:
                clave = str(partes[-1])
                ubicacion = CAMPOS_AMIGABLES.get(clave, clave.replace("_", " "))
            texto = texto_amigable(str(detalle.get("msg") or ""))
            mensaje_error(f"{ubicacion}: {texto}." if ubicacion else f"{texto}.")


def notificar(mensaje: str, tipo: str = "positive") -> None:
    ui.notify(mensaje, type=tipo)


def confirmar_accion(
    titulo: str,
    texto: str,
    al_confirmar: Callable[[], Any],
    *,
    etiqueta_confirmar: str = "Confirmar",
    peligro: bool = True,
) -> Any:
    with ui.dialog() as dialogo, ui.card().classes("orq-confirmacion"):
        ui.label(titulo).classes("orq-confirmacion-titulo")
        ui.label(texto).classes("orq-confirmacion-texto")
        with ui.row().classes("orq-confirmacion-acciones w-full"):
            boton_orquidea("Cancelar", dialogo.close, variante="secundario")

            def aceptar() -> None:
                dialogo.close()
                al_confirmar()

            boton_orquidea(
                etiqueta_confirmar, aceptar, variante="peligro" if peligro else "primario"
            )
    dialogo.open()
    return dialogo


def esqueleto(alto: int = 16, ancho: str = "100%") -> Any:
    return ui.html(
        f'<div class="orq-esqueleto" style="height:{alto}px;width:{ancho}"></div>'
    )


__all__ = [
    "barra_acciones",
    "boton_enlace",
    "boton_orquidea",
    "campo_orquidea",
    "confirmar_accion",
    "esqueleto",
    "mensaje_error",
    "mostrar_error",
    "notificar",
    "numero_orquidea",
    "seccion_formulario",
    "selector_orquidea",
    "texto_amigable",
]
