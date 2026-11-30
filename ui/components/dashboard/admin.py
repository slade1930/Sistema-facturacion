"""Adaptación del shell de dashboards a las pantallas de administración.

Las pantallas históricas siguen usando los componentes ACETATO (tablas,
formularios y botones). Este módulo solo coloca esa contenido dentro del shell
nuevo, sin reindentar cada página ni sustituir los generadores compartidos que
usan las pruebas de la interfaz.
"""

from __future__ import annotations

from typing import Any, Sequence

from components.acetato_recursos import inyectar_admin
from components.dashboard.layout import construir_shell

MIGAS_PANEL: tuple[str, str] = ("Panel", "/admin/panel")


def dashboard_admin(
    titulo: str,
    *,
    ruta_activa: str = "/admin/panel",
    migas: str | Sequence[tuple[str, str | None]] | None = None,
    **kwargs: Any,
) -> Any:
    """Abre el shell del dashboard para una pantalla de administración.

    El contexto queda abierto a propósito: ``montar_admin`` y ``montar_layout``
    se llamaban antes de crear el resto de la página, así que todo lo que se
    construya después cae dentro de ``<main>``. La firma acepta ``migas`` como
    texto para las antiguas llamadas de ``montar_layout``.
    """
    inyectar_admin()
    migas_dashboard: Sequence[tuple[str, str | None]] | None
    if isinstance(migas, str):
        migas_dashboard = (MIGAS_PANEL, (migas, None))
    else:
        migas_dashboard = migas
    shell, _slot = construir_shell(
        titulo,
        ruta_activa=ruta_activa,
        rol="admin",
        migas=migas_dashboard,
        **kwargs,
    )
    # El slot de contenido se deja abierto a propósito: las páginas administrativas
    # crean sus componentes justo después de llamar a esta función.
    return shell


__all__ = ["dashboard_admin"]
