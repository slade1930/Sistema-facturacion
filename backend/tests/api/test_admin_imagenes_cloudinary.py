"""Subida de imágenes de catálogo a Cloudinary desde el admin."""

import base64
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.admin import catalogo as catalogo_admin

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
    "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.fixture
def nube_falsa(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Sustituye Cloudinary por una función local y registra lo que recibe."""
    estado = {"subidas": [], "borrados": [], "contador": 0}

    def falso_subir(contenido: bytes, carpeta: str) -> dict[str, str]:
        estado["contador"] += 1
        numero = estado["contador"]
        estado["subidas"].append((carpeta, contenido))
        return {
            "secure_url": f"https://res.cloudinary.com/prueba/image/upload/{numero}.png",
            "public_id": f"{carpeta}/{numero}",
        }

    def falso_borrar(public_id: str) -> None:
        estado["borrados"].append(public_id)

    monkeypatch.setattr(catalogo_admin.cloudinary_service, "subir_imagen", falso_subir)
    monkeypatch.setattr(
        catalogo_admin.cloudinary_service, "eliminar_imagen", falso_borrar
    )
    return estado


def _archivos(nombre: str = "foto.png", contenido: bytes = PNG, tipo: str = "image/png"):
    return {"archivo": (nombre, contenido, tipo)}


def _crear_categoria(client: TestClient) -> int:
    respuesta = client.post(
        "/api/v1/admin/catalogo/categorias",
        json={"nombre": "Categoría Imagen Nube", "sector": "tecnologia"},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()["id"]


def _crear_producto(client: TestClient, categoria_id: int) -> int:
    respuesta = client.post(
        "/api/v1/admin/catalogo/productos",
        json={
            "categoria_id": categoria_id,
            "nombre": "Producto Imagen Nube",
            "sku": "SKU-IMAGEN-NUBE",
            "precio_caja": "25.00",
            "precio_unidad": "2.50",
            "unidades_por_caja": 10,
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()["id"]


def test_subir_imagen_de_categoria_guarda_url_y_public_id(
    client: TestClient, nube_falsa: dict
) -> None:
    categoria_id = _crear_categoria(client)

    respuesta = client.post(
        f"/api/v1/admin/catalogo/categorias/{categoria_id}/imagen",
        files=_archivos(),
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["imagen"].startswith("https://res.cloudinary.com/")
    assert datos["imagen_public_id"] == "catalogo/categorias/1"
    assert nube_falsa["subidas"][0][0] == "catalogo/categorias"

    detalle = client.get(f"/api/v1/admin/catalogo/categorias/{categoria_id}")
    assert detalle.json()["imagen"] == datos["imagen"]

    auditoria = client.get(
        "/api/v1/admin/auditoria", params={"accion": "categoria_imagen_actualizada"}
    )
    assert auditoria.json()["total"] >= 1


def test_reemplazar_imagen_de_producto_borra_la_anterior(
    client: TestClient, nube_falsa: dict
) -> None:
    categoria_id = _crear_categoria(client)
    producto_id = _crear_producto(client, categoria_id)
    url = f"/api/v1/admin/catalogo/productos/{producto_id}/imagen"

    primera = client.post(url, files=_archivos())
    assert primera.status_code == 200, primera.text
    segunda = client.post(url, files=_archivos(nombre="otra.png"))
    assert segunda.status_code == 200, segunda.text

    assert primera.json()["imagen"] != segunda.json()["imagen"]
    assert nube_falsa["borrados"] == ["catalogo/productos/1"]
    assert segunda.json()["imagen_public_id"] == "catalogo/productos/2"

    detalle = client.get(f"/api/v1/admin/catalogo/productos/{producto_id}")
    assert detalle.json()["imagen"] == segunda.json()["imagen"]
    assert detalle.json()["imagen_public_id"] == "catalogo/productos/2"


def test_archivo_no_imagen_da_422_y_no_sube(
    client: TestClient, nube_falsa: dict
) -> None:
    categoria_id = _crear_categoria(client)

    respuesta = client.post(
        f"/api/v1/admin/catalogo/categorias/{categoria_id}/imagen",
        files=_archivos(nombre="foto.txt", contenido=b"no soy imagen"),
    )

    assert respuesta.status_code == 422
    assert not nube_falsa["subidas"]


def test_cloudinary_sin_configurar_da_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    categoria_id = _crear_categoria(client)

    def sin_configuracion(contenido: bytes, carpeta: str) -> dict[str, str]:
        raise RuntimeError("Cloudinary no está configurado: definí las variables.")

    monkeypatch.setattr(
        catalogo_admin.cloudinary_service, "subir_imagen", sin_configuracion
    )

    respuesta = client.post(
        f"/api/v1/admin/catalogo/categorias/{categoria_id}/imagen",
        files=_archivos(),
    )

    assert respuesta.status_code == 503
    assert "CLOUDINARY" not in respuesta.json()["detail"]
