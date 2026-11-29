"""Pruebas de la siembra demo: idempotente, marcada y útil para el ranking."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.catalogo import Categoria, ClienteB2B, PedidoB2B, Producto
from app.models.inventario import Inventario
from app.services import recomendaciones_frio
from app.services.seed_demo_recomendaciones import sembrar_demo

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def _db():
    motor = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(motor)
    return motor, sessionmaker(bind=motor, expire_on_commit=False)()


def _catalogo(db, sector: str, nombres: list[str]) -> list[Producto]:
    categoria = Categoria(nombre=f"Cat {sector}", sector=sector)
    db.add(categoria)
    db.flush()
    productos = []
    for nombre in nombres:
        producto = Producto(
            categoria_id=categoria.id,
            nombre=nombre,
            sku=f"SKU-{sector}-{nombre}",
            precio_caja=Decimal("10.00"),
            precio_unidad=Decimal("1.00"),
            unidades_por_caja=10,
            estado_activo=True,
            imagen=f"https://res.cloudinary.com/demo/image/upload/{nombre}.jpg",
            fecha_creacion=AHORA,
        )
        db.add(producto)
        db.flush()
        db.add(
            Inventario(
                producto_id=producto.id,
                existencias=Decimal("20"),
                stock_minimo=Decimal("0"),
            )
        )
        productos.append(producto)
    db.commit()
    return productos


def test_siembra_es_idempotente_y_esta_marcada():
    motor, db = _db()
    try:
        productos = _catalogo(db, "tecnologia", ["Teclado", "Monitor", "Laptop"])
        primero = sembrar_demo(db, sectores=["tecnologia"], ahora=AHORA)
        db.commit()
        segundo = sembrar_demo(db, sectores=["tecnologia"], ahora=AHORA)
        db.commit()

        assert primero.empresas_creadas == 4
        assert primero.pedidos_creados == 4
        assert primero.sectores["tecnologia"] == 4
        assert segundo.empresas_creadas == 0
        assert segundo.empresas_reutilizadas == 4
        assert segundo.pedidos_creados == 0
        assert segundo.pedidos_omitidos == 4

        rucs = db.scalars(
            select(ClienteB2B.ruc).where(ClienteB2B.ruc.like("DEMO-FRIO-%"))
        ).all()
        assert len(rucs) == 4
        pedidos = db.scalars(
            select(PedidoB2B).where(PedidoB2B.notas.like("Datos de demostración%"))
        ).all()
        assert len(pedidos) == 4
        assert all(pedido.clave_idempotencia.startswith("demo-frio-") for pedido in pedidos)
        assert all(len(pedido.lineas) == len(productos) for pedido in pedidos)

        total = db.scalar(select(func.count()).select_from(PedidoB2B))
        assert total == 4
    finally:
        db.close()
        motor.dispose()


def test_siembra_alimenta_el_ranking_de_una_empresa_nueva():
    motor, db = _db()
    try:
        _catalogo(db, "tecnologia", ["Teclado", "Monitor", "Laptop"])
        sembrar_demo(db, sectores=["tecnologia"], ahora=AHORA)
        db.commit()

        nueva = ClienteB2B(
            nombre_empresa="Empresa nueva real",
            ruc="REAL-NUEVA-1",
            email_contacto="nueva@ejemplo.invalid",
            sector="tecnologia",
            activo=True,
        )
        db.add(nueva)
        db.commit()

        resultado = recomendaciones_frio.recomendar_para_empresa(
            db,
            nueva.id,
            n=3,
            hoy=AHORA,
            min_empresas=3,
            decaimiento_dias=90,
            ventana_dias=365,
        )
        assert resultado["es_arranque"] is True
        assert len(resultado["recomendaciones"]) == 3
        assert all(
            item["origen"] == "sector" for item in resultado["recomendaciones"]
        )
        assert all(
            item["razon"] == "Lo piden 4 de 5 empresas de tecnología"
            for item in resultado["recomendaciones"]
        )
    finally:
        db.close()
        motor.dispose()


def test_sector_sin_productos_se_omite():
    motor, db = _db()
    try:
        resumen = sembrar_demo(db, sectores=["salud"], ahora=AHORA)
        assert resumen.empresas_creadas == 0
        assert resumen.pedidos_creados == 0
        assert resumen.omitidos
    finally:
        db.close()
        motor.dispose()
