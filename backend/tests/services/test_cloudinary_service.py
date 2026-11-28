"""Servicio de imágenes: configura Cloudinary sin secretos en el repo."""

import pytest

from app.services import cloudinary_service

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00"
    b"\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def entorno_cloudinary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "cloud-de-prueba")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "123456789012345")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "secreto-de-prueba")


def test_subir_imagen_devuelve_url_y_public_id(
    entorno_cloudinary, monkeypatch: pytest.MonkeyPatch
) -> None:
    vistos = {}

    def falso_upload(archivo, **argumentos):
        vistos["argumentos"] = argumentos
        vistos["bytes"] = archivo.read()
        return {
            "secure_url": "https://res.cloudinary.com/prueba/image/upload/x.png",
            "public_id": "catalogo/productos/x",
        }

    monkeypatch.setattr(cloudinary_service, "upload", falso_upload)

    resultado = cloudinary_service.subir_imagen(PNG, "catalogo/productos/")

    assert resultado["secure_url"].startswith("https://")
    assert resultado["public_id"] == "catalogo/productos/x"
    assert vistos["argumentos"]["folder"] == "catalogo/productos"
    assert vistos["bytes"] == PNG


def test_subir_imagen_sin_configuracion_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    for nombre in (
        "CLOUDINARY_CLOUD_NAME",
        "CLOUDINARY_API_KEY",
        "CLOUDINARY_API_SECRET",
    ):
        monkeypatch.delenv(nombre, raising=False)

    with pytest.raises(RuntimeError, match="Cloudinary no está configurado"):
        cloudinary_service.subir_imagen(PNG, "catalogo/productos")


def test_eliminar_imagen_llama_al_sdk(
    entorno_cloudinary, monkeypatch: pytest.MonkeyPatch
) -> None:
    borrados = []
    monkeypatch.setattr(
        cloudinary_service, "destroy", lambda public_id: borrados.append(public_id)
    )

    cloudinary_service.eliminar_imagen("catalogo/productos/x")
    cloudinary_service.eliminar_imagen(None)

    assert borrados == ["catalogo/productos/x"]
