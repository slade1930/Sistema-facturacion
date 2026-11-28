from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image


# Carpeta backend/media. Hoy solo guarda logos; las imágenes de catálogo van
# a Cloudinary y en la base se guarda la URL segura y su public_id.
CARPETA_MEDIA = Path(__file__).resolve().parents[2] / "media"

TAMANO_MAXIMO = 5 * 1024 * 1024

FORMATOS_PERMITIDOS = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

FORMATOS_REALES = {
    "png": "PNG",
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "webp": "WEBP",
}


def validar_imagen(
    contenido: bytes,
    nombre_archivo: str,
    tipo_contenido: str,
) -> str:
    """Valida bytes de imagen y devuelve la extensión normalizada.

    La usan el logo local y la subida a Cloudinary, para que las dos rutas
    acepten exactamente lo mismo.
    """
    if not contenido:
        raise ValueError("El archivo está vacío.")

    if len(contenido) > TAMANO_MAXIMO:
        raise ValueError("El logo no puede superar los 5 MB.")

    # El nombre del usuario no se usa para guardar: nada de rutas ni "..".
    if (
        ".." in nombre_archivo
        or "\\" in nombre_archivo
        or Path(nombre_archivo).name != nombre_archivo
    ):
        raise ValueError("Nombre de archivo no permitido.")

    extension = Path(nombre_archivo).suffix.lower().lstrip(".")

    if extension not in FORMATOS_PERMITIDOS:
        raise ValueError("Formato no permitido. Use PNG, JPG o WEBP.")

    if tipo_contenido != FORMATOS_PERMITIDOS[extension]:
        raise ValueError("El tipo de archivo no coincide con su extensión.")

    # Comprobar la firma real del archivo.
    if extension == "png":
        valido = contenido.startswith(b"\x89PNG\r\n\x1a\n")
    elif extension in ("jpg", "jpeg"):
        valido = contenido.startswith(b"\xff\xd8\xff")
    else:
        valido = (
            len(contenido) >= 12
            and contenido.startswith(b"RIFF")
            and contenido[8:12] == b"WEBP"
        )

    if not valido:
        raise ValueError("El contenido no corresponde a una imagen válida.")

    # La firma no basta: un PNG cortado también la trae. Pillow verify()
    # y una segunda lectura completa antes de escribir nada en disco.
    try:
        with Image.open(BytesIO(contenido)) as imagen:
            formato_real = imagen.format
            imagen.verify()
        with Image.open(BytesIO(contenido)) as imagen:
            imagen.load()
    except Exception as exc:
        raise ValueError("El contenido no es una imagen legible.") from exc

    if formato_real != FORMATOS_REALES[extension]:
        raise ValueError("El formato real no coincide con la extensión.")

    return extension


def guardar_logo(
    contenido: bytes,
    nombre_archivo: str,
    tipo_contenido: str,
) -> str:
    """Guarda un logo local y devuelve su ruta relativa."""
    extension = validar_imagen(contenido, nombre_archivo, tipo_contenido)

    CARPETA_MEDIA.mkdir(parents=True, exist_ok=True)
    nombre_nuevo = f"{uuid4().hex}.{extension}"
    ruta = CARPETA_MEDIA / nombre_nuevo
    ruta.write_bytes(contenido)
    return f"media/{nombre_nuevo}"


def ruta_segura_media(ruta_relativa: str | None) -> Path | None:
    """Devuelve la ruta solo si apunta a un archivo directo dentro de media."""
    if not ruta_relativa:
        return None

    if ".." in ruta_relativa or "\\" in ruta_relativa:
        return None

    partes = Path(ruta_relativa).parts
    if len(partes) != 2 or partes[0] != "media":
        return None

    candidata = (CARPETA_MEDIA / partes[1]).resolve()
    if candidata.parent != CARPETA_MEDIA.resolve():
        return None

    return candidata


def borrar_logo(ruta_relativa: str | None) -> None:
    """Borra un logo anterior solo si está dentro de backend/media."""
    ruta = ruta_segura_media(ruta_relativa)
    if ruta is not None and ruta.is_file():
        ruta.unlink()
