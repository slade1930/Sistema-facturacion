"""Almacenamiento global de imágenes en Cloudinary.

Los valores se leen del entorno; nunca se escriben en el código ni en logs.
"""

import os
from io import BytesIO
from typing import Any

import cloudinary
from cloudinary.uploader import destroy, upload


def configurar() -> None:
    """Configura el SDK con las variables de entorno del equipo."""
    cloud_name = (os.getenv("CLOUDINARY_CLOUD_NAME") or "").strip()
    api_key = (os.getenv("CLOUDINARY_API_KEY") or "").strip()
    api_secret = (os.getenv("CLOUDINARY_API_SECRET") or "").strip()
    if not (cloud_name and api_key and api_secret):
        raise RuntimeError(
            "Cloudinary no está configurado: definí CLOUDINARY_CLOUD_NAME, "
            "CLOUDINARY_API_KEY y CLOUDINARY_API_SECRET en .env.local."
        )
    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def subir_imagen(archivo: bytes, carpeta: str) -> dict[str, str]:
    """Sube la imagen y devuelve ``secure_url`` y ``public_id``."""
    configurar()

    if not archivo:
        raise ValueError("El archivo está vacío.")
    destino = (carpeta or "").strip().strip("/")
    if not destino or ".." in destino or "\\" in destino:
        raise ValueError("Carpeta de Cloudinary no permitida.")

    respuesta: dict[str, Any] = upload(
        BytesIO(archivo),
        folder=destino,
        resource_type="image",
        overwrite=False,
        unique_filename=True,
    )
    return {
        "secure_url": str(respuesta["secure_url"]),
        "public_id": str(respuesta["public_id"]),
    }


def eliminar_imagen(public_id: str | None) -> None:
    """Borra una imagen anterior. Si no hay public_id, no hace nada."""
    if not public_id:
        return
    if ".." in public_id or "\\" in public_id:
        raise ValueError("public_id de Cloudinary no permitido.")
    configurar()
    destroy(public_id)
