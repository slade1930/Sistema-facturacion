"""Pruebas de las pantallas de ML: roles, estados, auditoría y calidad."""

from __future__ import annotations

import time
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ml.asistente import intenciones
from app.models.facturacion import EstadoFactura, Factura
from app.services import ml_estado, ml_entrenamiento
from app.services.auth import limpiar_intentos

CLAVE = "Clave1234"


@pytest.fixture(autouse=True)
def sin_cache():
    ml_estado.invalidar_cache()
    yield
    ml_estado.invalidar_cache()


def _empresa(client: TestClient, sufijo: str) -> dict:
    nombre = f"Empresa ML UI {sufijo}"
    limpiar_intentos("testclient", nombre)
    registro = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre_empresa": nombre,
            "ruc": f"MLUI-{sufijo}",
            "direccion": "Calle ML 1",
            "telefono": "60000011",
            "correo": f"{sufijo}@ejemplo.local",
            "sucursal": "Central",
            "contrasena": CLAVE,
            "sector": "tecnologia",
        },
    )
    assert registro.status_code == 200, registro.text
    ingreso = client.post(
        "/api/v1/auth/login",
        json={"nombre_empresa": nombre, "contrasena": CLAVE},
    )
    assert ingreso.status_code == 200, ingreso.text
    datos = ingreso.json()
    yield {
        "headers": {"Authorization": "Bearer " + datos["token"]},
        "cliente_id": datos["empresa"]["id"],
        "nombre": nombre,
    }
    limpiar_intentos("testclient", nombre)


def _factura(
    db: Session,
    cliente_id: int,
    cliente_nombre: str,
    total: str,
    *,
    estado: EstadoFactura = EstadoFactura.EMITIDA,
    en_revision: bool = False,
) -> Factura:
    unico = uuid4().hex
    factura = Factura(
        numero_serie=f"MLU{unico[:12]}",
        codigo_verificacion=unico[:12],
        fecha=None,
        cliente_id=cliente_id,
        cliente_nombre=cliente_nombre,
        cliente_ruc=f"RUC-{unico[:8]}",
        total=Decimal(total),
        subtotal=Decimal(total),
        base_gravada=Decimal(total),
        estado=estado,
        en_revision=en_revision,
    )
    # `fecha` es Date y el modelo la exige; se asigna aparte para evitar
    # dependencias de la zona horaria al construir el objeto.
    from datetime import date

    factura.fecha = date.today()
    db.add(factura)
    db.flush()
    return factura


def test_portal_ml_exige_rol_empresa(client: TestClient, db: Session) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    rutas = [
        ("get", "/api/v1/portal/ml/pronostico"),
        ("get", "/api/v1/portal/ml/recomendaciones"),
        ("post", "/api/v1/portal/ml/asistente/consultar"),
    ]
    for metodo, ruta in rutas:
        respuesta = client.request(
            metodo.upper(), ruta, json={"pregunta": "hola"}
        )
        assert respuesta.status_code == 403, respuesta.text
        autorizada = client.request(
            metodo.upper(),
            ruta,
            headers=empresa["headers"],
            json={"pregunta": "hola"},
        )
        assert autorizada.status_code == 200, autorizada.text


def test_admin_ml_exige_rol_admin(client: TestClient, db: Session) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    respuesta = client.get(
        "/api/v1/admin/ml/anomalias", headers=empresa["headers"]
    )
    assert respuesta.status_code == 403, respuesta.text
    reentrenar = client.post(
        "/api/v1/admin/ml/reentrenar",
        headers=empresa["headers"],
        json={"modelos": ["asistente"]},
    )
    assert reentrenar.status_code == 403, reentrenar.text
    admin = client.get("/api/v1/ml/estado")
    assert admin.status_code == 200, admin.text


def test_pronostico_sin_modelo_no_muestra_cifras(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    from app.api.v1.endpoints.ml import pronostico as modulo_pronostico

    monkeypatch.setattr(
        modulo_pronostico, "_cargar_mejor_modelo", lambda: (None, None)
    )
    respuesta = client.get(
        "/api/v1/portal/ml/pronostico", headers=empresa["headers"]
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["evaluado"] is False
    assert datos["modelo"] is None
    assert datos["resultado"] == {"motivo": "sin modelo"}


def test_pronostico_nunca_devuelve_meses_negativos(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    from app.api.v1.endpoints.ml import pronostico as modulo_pronostico
    from app.services import ml_ui

    visto: dict[str, list[float]] = {}

    def predecir(artefacto: dict, horizonte: int) -> list[float]:
        visto["historia"] = list(artefacto.get("historia") or [])
        return [-5.0, 3.456]

    monkeypatch.setattr(
        modulo_pronostico,
        "_cargar_mejor_modelo",
        lambda: (
            "modelo-falso",
            {"tipo": "lstm", "ventana": 1, "horizonte": 6, "historia": [999.0]},
        ),
    )
    monkeypatch.setattr(modulo_pronostico, "_predecir", predecir)
    monkeypatch.setattr(
        ml_ui,
        "_serie_de_empresa",
        lambda db, cliente_id: (["2026-01", "2026-02"], [10.0, 20.0]),
    )
    respuesta = client.get(
        "/api/v1/portal/ml/pronostico?meses=2", headers=empresa["headers"]
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["evaluado"] is True
    assert visto["historia"] == [10.0, 20.0]
    assert datos["resultado"]["empresa_id"] == empresa["cliente_id"]
    assert datos["resultado"]["valores"] == [0.0, 3.46]
    assert datos["resultado"]["periodos"] == ["2026-03", "2026-04"]


def test_pronostico_empresa_con_historial_corto_usa_linea_base(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    from app.api.v1.endpoints.ml import pronostico as modulo_pronostico
    from app.services import ml_ui

    periodos = [f"2026-{mes:02d}" for mes in range(1, 7)]
    serie = [100.0, 200.0, 300.0, 400.0, 500.0, 600.0]
    monkeypatch.setattr(
        modulo_pronostico,
        "_cargar_mejor_modelo",
        lambda: (
            "pronostico_lstm.pt",
            {
                "tipo": "lstm",
                "ventana": 12,
                "horizonte": 6,
                "historia": [1.0] * 20,
            },
        ),
    )
    monkeypatch.setattr(
        ml_ui, "_serie_de_empresa", lambda db, cliente_id: (periodos, serie)
    )
    respuesta = client.get(
        "/api/v1/portal/ml/pronostico?meses=6", headers=empresa["headers"]
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["evaluado"] is True
    assert datos["modelo"] == "pronostico-linea-base-historial"
    assert datos["resultado"]["valores"] == [350.0] * 6
    assert datos["resultado"]["periodos"] == [
        "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12",
    ]
    assert datos["resultado"]["origen"] == "historial propio"


def test_pronostico_empresa_con_horizonte_largo_tambien_proyecta(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    from app.api.v1.endpoints.ml import pronostico as modulo_pronostico
    from app.services import ml_ui

    periodos = [f"2025-{mes:02d}" for mes in range(1, 13)]
    serie = [float(mes * 100) for mes in range(1, 13)]
    monkeypatch.setattr(
        modulo_pronostico,
        "_cargar_mejor_modelo",
        lambda: (
            "pronostico_lstm.pt",
            {
                "tipo": "lstm",
                "ventana": 12,
                "horizonte": 6,
                "historia": [1.0] * 20,
            },
        ),
    )
    monkeypatch.setattr(
        ml_ui, "_serie_de_empresa", lambda db, cliente_id: (periodos, serie)
    )
    respuesta = client.get(
        "/api/v1/portal/ml/pronostico?meses=12", headers=empresa["headers"]
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["evaluado"] is True
    assert datos["modelo"] == "pronostico-linea-base-historial"
    assert len(datos["resultado"]["valores"]) == 12
    assert datos["resultado"]["periodos"][0] == "2026-01"
    assert datos["resultado"]["periodos"][-1] == "2026-12"


def test_pronostico_empresa_sin_facturas_no_inventa_cifras(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    from app.api.v1.endpoints.ml import pronostico as modulo_pronostico
    from app.services import ml_ui

    monkeypatch.setattr(
        modulo_pronostico,
        "_cargar_mejor_modelo",
        lambda: ("pronostico_lstm.pt", {"tipo": "lstm", "ventana": 12}),
    )
    monkeypatch.setattr(
        ml_ui, "_serie_de_empresa", lambda db, cliente_id: ([], [])
    )
    respuesta = client.get(
        "/api/v1/portal/ml/pronostico", headers=empresa["headers"]
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["evaluado"] is False
    assert datos["resultado"] == {"motivo": "sin datos"}
    assert "valores" not in datos["resultado"]


def test_asistente_portal_fuerza_su_empresa_y_totales_coinciden(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    propio = next(_empresa(client, uuid4().hex[:6]))
    ajeno = next(_empresa(client, uuid4().hex[:6]))
    from app.services import ml_ui

    propia = _factura(db, propio["cliente_id"], propio["nombre"], "100.00")
    _factura(db, ajeno["cliente_id"], ajeno["nombre"], "999.00")
    monkeypatch.setattr(
        ml_ui.modelo_asistente,
        "predecir",
        lambda pregunta, hoy=None: intenciones.Intencion("ventas_por_cliente", 0.9, {}),
    )
    respuesta = client.post(
        "/api/v1/portal/ml/asistente/consultar",
        headers=propio["headers"],
        json={"pregunta": "¿cuánto facturamos por cliente?"},
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["resultado"]["intencion"] == "ventas_por_cliente"
    esperado = Decimal("100.00")
    assert Decimal(datos["resultado"]["total"]) == esperado
    assert [fila["cliente"] for fila in datos["resultado"]["datos"]] == [
        propio["nombre"]
    ]
    assert propia.estado == EstadoFactura.EMITIDA

    monkeypatch.setattr(
        ml_ui.modelo_asistente,
        "predecir",
        lambda pregunta, hoy=None: intenciones.Intencion("facturas_en_revision", 0.9, {}),
    )
    bloqueada = client.post(
        "/api/v1/portal/ml/asistente/consultar",
        headers=propio["headers"],
        json={"pregunta": "¿cuántas facturas están en revisión?"},
    )
    assert bloqueada.status_code == 200, bloqueada.text
    assert bloqueada.json()["resultado"]["intencion"] is None
    assert bloqueada.json()["resultado"]["datos"] == []


def test_revision_de_anomalias_audita_y_no_cambia_estado_contable(
    client: TestClient, db: Session
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    factura = _factura(
        db,
        empresa["cliente_id"],
        empresa["nombre"],
        "250.00",
        en_revision=True,
    )
    factura.puntaje_anomalia = Decimal("88.20")
    db.flush()
    estado_antes = factura.estado
    score_antes = factura.puntaje_anomalia

    respuesta = client.post(
        f"/api/v1/admin/ml/anomalias/{factura.id}/revision",
        json={"accion": "escalada", "nota": "Revisar con contabilidad"},
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["revision"]["estado"] == "escalada"
    assert datos["revision"]["nota"] == "Revisar con contabilidad"
    assert datos["estado_contable"] == EstadoFactura.EMITIDA.value
    assert factura.estado == estado_antes
    assert factura.puntaje_anomalia == score_antes

    auditoria = client.get(
        "/api/v1/admin/auditoria",
        params={"accion": "ml_anomalia_escalada"},
    )
    assert auditoria.status_code == 200, auditoria.text
    assert any(
        str(factura.id) in (evento["detalle"] or "")
        for evento in auditoria.json()["items"]
    )

    bandeja = client.get(
        "/api/v1/admin/ml/anomalias",
        params={"estado_revision": "escalada", "limite": 5},
    )
    assert bandeja.status_code == 200, bandeja.text
    assert any(item["factura_id"] == factura.id for item in bandeja.json()["items"])


def test_exportar_anomalias_csv_y_pdf(client: TestClient, db: Session) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    _factura(db, empresa["cliente_id"], empresa["nombre"], "10.00", en_revision=True)
    csv = client.get("/api/v1/admin/ml/anomalias/exportar", params={"formato": "csv"})
    assert csv.status_code == 200, csv.text
    assert "factura_id" in csv.text
    pdf = client.get("/api/v1/admin/ml/anomalias/exportar", params={"formato": "pdf"})
    assert pdf.status_code == 200, pdf.text[:200]
    assert pdf.content.startswith(b"%PDF")


def test_recomendaciones_admin_excluye_productos_sin_stock(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import ml_ui, recomendaciones_frio

    monkeypatch.setattr(
        ml_ui.recomendaciones_api,
        "get_recomendaciones",
        lambda **kwargs: {
            "evaluado": True,
            "modelo": "modelo-falso",
            "resultado": {
                "producto_ids": [],
                "recomendaciones": [
                    {"producto_id": 1},
                    {"producto_id": 2},
                ],
                "n": 2,
            },
        },
    )
    monkeypatch.setattr(
        recomendaciones_frio, "productos_disponibles", lambda db, ids: {1: object()}
    )
    respuesta = client.get("/api/v1/admin/ml/recomendaciones?n=2")
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert [item["producto_id"] for item in datos["resultado"]["recomendaciones"]] == [1]


def test_opciones_ml_se_filtran_segun_el_rol(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import ml_ui

    empresa = next(_empresa(client, uuid4().hex[:6]))
    vistos: list[int | None] = []

    def capturar(db: Session, *, cliente_id: int | None = None) -> dict:
        vistos.append(cliente_id)
        return {"categorias": [], "productos": [], "empresas": []}

    monkeypatch.setattr(ml_ui, "opciones_ml", capturar)

    portal = client.get(
        "/api/v1/ml/opciones", headers=empresa["headers"]
    )
    admin = client.get("/api/v1/ml/opciones")
    assert portal.status_code == 200, portal.text
    assert admin.status_code == 200, admin.text
    assert vistos == [empresa["cliente_id"], None]


def test_asistente_guiado_respeta_rol_y_parametros(
    client: TestClient, db: Session
) -> None:
    from datetime import date

    propio = next(_empresa(client, uuid4().hex[:6]))
    ajeno = next(_empresa(client, uuid4().hex[:6]))
    anio = date.today().year
    _factura(db, propio["cliente_id"], propio["nombre"], "100.00")
    _factura(db, ajeno["cliente_id"], ajeno["nombre"], "999.00")

    ruta = "/api/v1/ml/asistente/consultar-guiada"
    cuerpo = {
        "intencion": "ventas_por_mes",
        "parametros": {"anio": anio, "empresa_id": ajeno["cliente_id"]},
    }
    portal = client.post(ruta, headers=propio["headers"], json=cuerpo)
    assert portal.status_code == 200, portal.text
    assert portal.json()["resultado"]["total"] == "100.00"
    assert portal.json()["resultado"]["intencion"] == "ventas_por_mes"

    administrador = client.post(ruta, json=cuerpo)
    assert administrador.status_code == 200, administrador.text
    assert administrador.json()["resultado"]["total"] == "999.00"

    bloqueada = client.post(
        ruta,
        headers=propio["headers"],
        json={"intencion": "facturas_en_revision", "parametros": {}},
    )
    assert bloqueada.status_code == 200, bloqueada.text
    assert bloqueada.json()["evaluado"] is False
    assert bloqueada.json()["resultado"]["datos"] == []

    desconocida = client.post(
        ruta,
        headers=propio["headers"],
        json={"intencion": "no_existe", "parametros": {}},
    )
    assert desconocida.status_code == 422, desconocida.text

    sin_empresa = client.post(
        ruta,
        json={
            "intencion": "ventas_por_cliente",
            "parametros": {"empresa_id": 999999},
        },
    )
    assert sin_empresa.status_code == 404, sin_empresa.text


def test_reentrenar_no_toca_el_estado_de_las_facturas(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    empresa = next(_empresa(client, uuid4().hex[:6]))
    factura = _factura(db, empresa["cliente_id"], empresa["nombre"], "75.00")
    estado_antes = factura.estado
    monkeypatch.setattr(
        ml_entrenamiento, "entrenar_modelo", lambda clave: {"frases": 1}
    )
    respuesta = client.post(
        "/api/v1/admin/ml/reentrenar", json={"modelos": ["asistente"]}
    )
    assert respuesta.status_code == 200, respuesta.text
    trabajo = respuesta.json()
    assert trabajo["pasos"][0]["clave"] == "asistente"
    consulta = None
    for _ in range(40):
        consulta = client.get(f"/api/v1/admin/ml/reentrenar/{trabajo['job_id']}")
        assert consulta.status_code == 200, consulta.text
        if consulta.json()["estado"] not in {"pendiente", "en curso"}:
            break
        time.sleep(0.05)
    assert consulta.json()["estado"] == "completado"
    assert factura.estado == estado_antes


def test_recomendaciones_entregan_origen_en_espanol(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import ml_ui, recomendaciones_frio

    monkeypatch.setattr(
        ml_ui.recomendaciones_api,
        "get_recomendaciones",
        lambda **kwargs: {
            "evaluado": True,
            "modelo": "recomendaciones_autoencoder",
            "resultado": {
                "recomendaciones": [
                    {"producto_id": 77, "fuente": "autoencoder", "puntaje": 0.9}
                ]
            },
        },
    )
    monkeypatch.setattr(
        recomendaciones_frio, "productos_disponibles", lambda db, ids: set(ids)
    )

    respuesta = ml_ui.recomendaciones_para_admin(
        db, empresa_id=None, sector=None, producto_ids=[], n=1
    )
    item = respuesta["resultado"]["recomendaciones"][0]
    assert item["origen"] == "historial propio"
    assert item["razon"] == "Basado en tus pedidos anteriores"

    nueva = ml_ui.recomendaciones_para_admin(
        db, empresa_id=None, sector="tecnologia", producto_ids=[], n=1
    )
    item_nuevo = nueva["resultado"]["recomendaciones"][0]
    assert item_nuevo["origen"] == "sector"
    assert item_nuevo["razon"] == "Lo piden empresas de tu sector"


def test_modelos_desconocidos_se_rechazan(client: TestClient) -> None:
    respuesta = client.post(
        "/api/v1/admin/ml/reentrenar", json={"modelos": ["no-existe"]}
    )
    assert respuesta.status_code == 422, respuesta.text
