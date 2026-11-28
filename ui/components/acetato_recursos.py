"""Recursos visuales de ACETATO: una sola inyección, con hash de caché."""

from functools import lru_cache
from hashlib import md5
from pathlib import Path
import re

from nicegui import ui

RAIZ = Path(__file__).resolve().parents[1] / "static"
CAPAS = (
    "acetato/tokens.css",
    "acetato/base.css",
    "acetato/layout.css",
    "acetato/componentes.css",
    "acetato/paginas.css",
)
ADMIN = "acetato/admin.css"
JS = (
    "vendor/gsap/gsap.min.js",
    "js/acetato.js",
)


@lru_cache(maxsize=1)
def version(*rutas: str) -> str:
    """Hash estable de todos los archivos que forman el sistema visual."""
    digest = md5()
    for relativa in rutas:
        archivo = RAIZ / relativa
        if archivo.exists():
            digest.update(archivo.read_bytes())
    return digest.hexdigest()[:10]


def color_token(nombre: str) -> str:
    """Lee un color desde tokens.css para no duplicarlo en Python."""
    archivo = RAIZ / "acetato" / "tokens.css"
    texto = archivo.read_text(encoding="utf-8") if archivo.exists() else ""
    patron = rf"--acetato-{re.escape(nombre)}\s*:\s*(#[0-9A-Fa-f]{{6}})\s*;"
    encontrado = re.search(patron, texto)
    if not encontrado:
        raise ValueError(f"Falta el token de color --acetato-{nombre} en tokens.css")
    return encontrado.group(1)


def _etiquetas() -> str:
    comun = version(*CAPAS, *JS)
    enlaces = [
        "<script>document.documentElement.lang = 'es';</script>",
        *[
            f'<link rel="stylesheet" href="/static/{ruta}?v={comun}">'
            for ruta in CAPAS
        ],
    ]
    guiones = [
        f'<script defer src="/static/{ruta}?v={comun}"></script>' for ruta in JS
    ]
    return "\n".join(enlaces + guiones)


def inyectar_recursos() -> None:
    """Se llama una sola vez al arrancar la interfaz."""
    ui.add_head_html(_etiquetas(), shared=True)


def inyectar_admin() -> None:
    """El CSS de administración solo viaja en las páginas del rol admin."""
    ui.add_head_html(
        f'<link rel="stylesheet" href="/static/{ADMIN}?v={version(ADMIN)}">',
        shared=False,
    )


__all__ = [
    "color_token",
    "inyectar_admin",
    "inyectar_recursos",
    "version",
]
