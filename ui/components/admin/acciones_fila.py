"""Acciones comunes para las tablas del administrador.

Cada pantalla declara qué operaciones puede realizar y este componente muestra
una barra que se habilita al elegir una fila. En móvil, las mismas operaciones
aparecen como botones compactos dentro de cada tarjeta.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from typing import Any

from nicegui import ui

from components.forms import confirmar_accion

Accion = Callable[[Any, dict[str, Any]], Any]


class AccionesFila:
    """Barra «Ver detalle / Actualizar / Eliminar» ligada a la fila elegida."""

    def __init__(
        self,
        *,
        nombre: str = "registro",
        ver: Accion | None = None,
        actualizar: Accion | None = None,
        eliminar: Accion | None = None,
        etiqueta_actualizar: str = "Actualizar",
        etiqueta_eliminar: str = "Eliminar",
        mensaje_confirmar: str | None = None,
        mensaje_eliminado: str = "Cambio guardado correctamente.",
        genero: str = "masculino",
    ) -> None:
        self.nombre = nombre
        self.articulo = "una" if genero == "femenino" else "un"
        self.participio = "seleccionada" if genero == "femenino" else "seleccionado"
        self._acciones: dict[str, Accion | None] = {
            "ver": ver,
            "actualizar": actualizar,
            "eliminar": eliminar,
        }
        self.etiqueta_actualizar = etiqueta_actualizar
        self.etiqueta_eliminar = etiqueta_eliminar
        self.mensaje_confirmar = (
            mensaje_confirmar or f"¿Confirmas la baja de este {nombre}?"
        )
        self.mensaje_eliminado = mensaje_eliminado
        self.id: Any = None
        self.fila: dict[str, Any] | None = None
        self._filas: dict[str, tuple[Any, dict[str, Any]]] = {}
        self._botones: dict[str, Any] = {}
        self._ayuda: Any = None

    def preparar(self, filas: list[dict[str, Any]], row_key: str = "id") -> None:
        """Asocia la clave visible de la tabla con la fila original del backend."""
        self._filas = {
            str(fila.get(row_key) or indice): (fila.get(row_key), fila)
            for indice, fila in enumerate(filas)
        }
        self.limpiar()

    def conectar(self, tabla: Any) -> Any:
        """Habilita la selección simple de la tabla y la liga a la barra."""
        tabla.props("selection=single")
        tabla.on_select(self.seleccionar)
        return tabla

    def crear_barra(self) -> None:
        """Crea la barra fuera de la zona que la página limpia al recargar."""
        with ui.row().classes("db-acciones-fila w-full items-center"):
            self._ayuda = ui.label(
                f"Selecciona {self.articulo} {self.nombre} para ver las opciones"
            ).classes("db-acciones-fila__ayuda")
            if self._acciones["ver"]:
                self._botones["ver"] = ui.button(
                    "Ver detalle", icon="visibility", on_click=lambda: self.ejecutar("ver")
                ).props("flat dense")
            if self._acciones["actualizar"]:
                self._botones["actualizar"] = ui.button(
                    self.etiqueta_actualizar,
                    icon="edit",
                    on_click=lambda: self.ejecutar("actualizar"),
                ).props("flat dense")
            if self._acciones["eliminar"]:
                self._botones["eliminar"] = ui.button(
                    self.etiqueta_eliminar,
                    icon="delete",
                    on_click=self._confirmar_eliminar,
                ).props("flat dense color=negative")
        self._sincronizar()

    def boton_movil(self, fila: Mapping[str, Any], row_key: str) -> None:
        """Muestra las mismas acciones en cada tarjeta de la vista móvil."""
        original = self._filas.get(str(fila.get("_clave")))
        datos = original[1] if original else dict(fila)
        identificador = original[0] if original else fila.get("_clave")
        with ui.row().classes("orq-fila-dato w-full db-acciones-fila__movil"):
            if self._acciones["ver"]:
                ui.button(
                    icon="visibility",
                    on_click=lambda: self.ejecutar(
                        "ver", datos=datos, identificador=identificador
                    ),
                ).props("flat dense").set_text("Ver")
            if self._acciones["actualizar"]:
                ui.button(
                    self.etiqueta_actualizar,
                    icon="edit",
                    on_click=lambda: self.ejecutar(
                        "actualizar", datos=datos, identificador=identificador
                    ),
                ).props("flat dense")
            if self._acciones["eliminar"]:
                ui.button(
                    self.etiqueta_eliminar,
                    icon="delete",
                    on_click=lambda: self._confirmar_eliminar(
                        datos=datos, identificador=identificador
                    ),
                ).props("flat dense color=negative")

    def seleccionar(self, evento: Any) -> None:
        seleccion = getattr(evento, "selection", None) or []
        if not seleccion:
            self.limpiar()
            return
        fila = seleccion[0]
        encontrado = self._filas.get(str(fila.get("_clave"))) if isinstance(fila, Mapping) else None
        self.fila = encontrado[1] if encontrado else None
        self.id = encontrado[0] if encontrado else None
        self._sincronizar()

    def limpiar(self) -> None:
        self.fila = None
        self.id = None
        self._sincronizar()

    def _sincronizar(self) -> None:
        if self._ayuda is not None:
            texto = (
                f"{self.nombre.title()} {self.participio}"
                if self.fila
                else f"Selecciona {self.articulo} {self.nombre} para ver las opciones"
            )
            self._ayuda.set_text(texto)
        for boton in self._botones.values():
            if self.fila is None:
                boton.disable()
            else:
                boton.enable()

    async def ejecutar(
        self,
        clave: str,
        *,
        mensaje: str | None = None,
        datos: dict[str, Any] | None = None,
        identificador: Any = None,
    ) -> None:
        accion = self._acciones.get(clave)
        fila = self.fila if datos is None else datos
        identity = self.id if identificador is None else identificador
        if fila is None or accion is None:
            return
        try:
            resultado = accion(identity, fila)
            if asyncio.iscoroutine(resultado):
                await resultado
            if mensaje:
                ui.notify(mensaje, type="positive")
        except Exception as exc:  # la API ya entrega el motivo legible al usuario
            ui.notify(str(exc), type="negative")

    def _confirmar_eliminar(
        self,
        *,
        datos: dict[str, Any] | None = None,
        identificador: Any = None,
    ) -> None:
        fila = self.fila if datos is None else datos
        if fila is None:
            return

        def aceptar() -> None:
            asyncio.create_task(
                self.ejecutar(
                    "eliminar",
                    mensaje=self.mensaje_eliminado,
                    datos=fila,
                    identificador=identificador if datos is not None else self.id,
                )
            )

        confirmar_accion(
            f"{self.etiqueta_eliminar} {self.nombre}",
            self.mensaje_confirmar,
            aceptar,
            etiqueta_confirmar=self.etiqueta_eliminar,
            peligro=True,
        )


__all__ = ["AccionesFila"]
