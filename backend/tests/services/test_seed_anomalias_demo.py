"""La siembra demo es idempotente, marca señales reales y limpia solo lo suyo."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

RAIZ = Path(__file__).resolve().parents[3]
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))

from app.db.base import Base  # noqa: E402
from app.models.catalogo import Categoria, ClienteB2B, EstadoPedido, PedidoB2B, Producto  # noqa: E402
from app.models.facturacion import Factura, LineaFactura  # noqa: E402
from app.models.inventario import Inventario  # noqa: E402
from app.models.ml_revision import RevisionAnomalia  # noqa: E402
import seed_anomalias_demo as semilla  # noqa: E402

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def bd(monkeypatch: pytest.MonkeyPatch):
    motor = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(motor)
    sesion = sessionmaker(bind=motor, expire_on_commit=False)

    db = sesion()
    for indice in range(3):
        db.add(
            ClienteB2B(
                nombre_empresa=f"ML Histórica {indice}",
                ruc=f"ML-HIST-{indice}",
                direccion="Dirección demo",
                telefono="0000-0000",
                email_contacto=f"hist{indice}@ejemplo.local",
                sucursal="Central",
                sector="tecnologia",
                activo=True,
                fecha_registro=AHORA,
            )
        )
    db.flush()
    categoria = Categoria(nombre="Tecnología", sector="tecnologia")
    db.add(categoria)
    db.flush()
    for indice in range(4):
        producto = Producto(
            categoria_id=categoria.id,
            nombre=f"Producto {indice}",
            sku=f"SKU-{indice}",
            precio_caja=Decimal("10.00") + indice,
            precio_unidad=Decimal("1.00"),
            unidades_por_caja=10,
            estado_activo=True,
            imagen=None,
            fecha_creacion=AHORA,
        )
        db.add(producto)
        db.flush()
        db.add(
            Inventario(
                producto_id=producto.id,
                existencias=Decimal("500"),
                stock_minimo=Decimal("0"),
            )
        )
    db.commit()
    db.close()

    monkeypatch.setattr(semilla, "get_session_local", lambda: sesion)
    # La numeración usa SQL de PostgreSQL; en SQLite la reemplazamos por un
    # contador local. La evaluación de anomalías sí es la real.
    contador = {"factura": 0, "oc": 0}
    monkeypatch.setattr(
        semilla,
        "siguiente_numero_factura",
        lambda db, anio: f"FAC-{anio}-{contador['factura'] + 1:05d}",
    )
    monkeypatch.setattr(
        semilla,
        "siguiente_numero_oc",
        lambda db, anio: f"OC-{anio}-{contador['oc'] + 1:05d}",
    )

    def codigo(numero, total, ruc):
        contador["factura"] += 1
        contador["oc"] += 1
        return "ABC123"

    monkeypatch.setattr(semilla, "generar_codigo_verificacion", codigo)
    yield sesion
    motor.dispose()


def test_siembra_idempotente_y_limpieza_solo_demo(bd, capsys) -> None:
    assert semilla.main([]) == 0
    primera = capsys.readouterr().out
    assert "Facturas demo creadas: 18" in primera
    # En esta base isolated el Isolation Forest ve solo las 18 facturas de la
    # prueba, no el histórico real: puede marcar menos casos que en producción.
    # Lo que se exige acá es que las marcas vengan de la evaluación real.
    total_marcadas = int(primera.split("Sugerencias marcadas: ")[1].split(".")[0])
    assert 1 <= total_marcadas < 18
    assert "Sin marcar: " in primera

    assert semilla.main([]) == 0
    segunda = capsys.readouterr().out
    assert "ya existían: 18" in segunda
    assert "Facturas demo creadas: 0" in segunda

    db = bd()
    assert db.scalar(select(func.count()).select_from(Factura)) == 18
    marcadas = db.scalars(
        select(Factura).where(Factura.en_revision.is_(True))
    ).all()
    assert len(marcadas) == total_marcadas
    assert all(
        "Isolation Forest" in (f.motivo_anomalia or "") for f in marcadas
    )
    db.close()

    assert semilla.main(["--limpiar"]) == 0
    limpieza = capsys.readouterr().out
    assert "18 facturas" in limpieza
    db = bd()
    assert db.scalar(select(func.count()).select_from(Factura)) == 0
    assert db.scalar(select(func.count()).select_from(PedidoB2B)) == 0
    assert db.scalar(select(func.count()).select_from(LineaFactura)) == 0
    assert db.scalar(select(func.count()).select_from(RevisionAnomalia)) == 0
    db.close()


def test_estados_contables_no_se_tocan(bd) -> None:
    semilla.main([])
    db = bd()
    estados = {str(f.estado) for f in db.scalars(select(Factura)).all()}
    assert estados == {"EstadoFactura.EMITIDA"}
    db.close()
