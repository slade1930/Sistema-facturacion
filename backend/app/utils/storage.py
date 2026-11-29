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

# Variantes de Content-Type que los navegadores y herramientas usan para el
# mismo formato. La firma real y Pillow siguen siendo la validación de fondo.
TIPOS_CONTENIDO_EQUIVALENTES = {
    "png": {"image/png", "image/x-png"},
    "jpg": {"image/jpeg", "image/jpg", "image/pjpeg", "image/x-pjpeg"},
    "jpeg": {"image/jpeg", "image/jpg", "image/pjpeg", "image/x-pjpeg"},
    "webp": {"image/webp", "image/x-webp"},
}

# Extensión canónica por formato real de Pillow.
EXTENSION_POR_FORMATO = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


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
        raise ValueError("La imagen no puede superar los 5 MB.")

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

    # El Content-Type es orientativo: si viene vacío se resuelve por la
    # extensión y la firma real; si viene, basta una variante conocida.
    tipo_declarado = (tipo_contenido or "").split(";")[0].strip().lower()
    if tipo_declarado and tipo_declarado not in TIPOS_CONTENIDO_EQUIVALENTES[extension]:
        raise ValueError("El tipo de archivo no coincide con su extensión.")

    # Comprobar la firma real del archivo según la extensión declarada.
    if extension == "png":
        firma_valida = contenido.startswith(b"\x89PNG\r\n\x1a\n")
    elif extension in ("jpg", "jpeg"):
        firma_valida = contenido.startswith(b"\xff\xd8\xff")
    else:
        firma_valida = (
            len(contenido) >= 12
            and contenido.startswith(b"RIFF")
            and contenido[8:12] == b"WEBP"
        )

    # La firma no basta: un PNG cortado también la trae. Pillow verify()
    # y una segunda lectura completa antes de escribir nada en disco.
    # Además Pillow identifica el formato real: una imagen válida guardada
    # con la extensión equivocada (p. ej. un WebP renombrado a .jpg) se
    # acepta con su formato real en vez de rechazarse de entrada.
    try:
        with Image.open(BytesIO(contenido)) as imagen:
            formato_real = imagen.format
            imagen.verify()
        with Image.open(BytesIO(contenido)) as imagen:
            imagen.load()
    except Exception as exc:
        if firma_valida:
            raise ValueError(
                "La cabecera coincide con la extensión, pero el archivo "
                "está dañado o no se pudo decodificar como imagen."
            ) from exc
        raise ValueError(
            "El contenido no corresponde a una imagen válida: la cabecera "
            "no coincide con la extensión declarada y el archivo no se "
            "pudo decodificar."
        ) from exc

    if formato_real not in FORMATOS_REALES.values():
        raise ValueError(
            f"El formato real de la imagen ({formato_real or 'desconocido'}) "
            "no está permitido. Use PNG, JPG o WEBP."
        )

    if formato_real != FORMATOS_REALES[extension]:
        # Extensión mal etiquetada pero contenido válido: se devuelve la
        # extensión real para que quien guarde el archivo use la correcta.
        return EXTENSION_POR_FORMATO[formato_real]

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
