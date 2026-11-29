#!/usr/bin/env python3
"""Siembra 18 facturas de demostración para la bandeja de anomalías.

Uso (sin secretos en el código):
  python scripts/ejecutar_con_entorno.py -- python scripts/seed_anomalias_demo.py
  python scripts/ejecutar_con_entorno.py -- python scripts/seed_anomalias_demo.py --limpiar

Reglas del equipo:
  * Reutiliza empresas existentes con RUC ``ML-HIST-*``; no crea cuentas ni
    contraseñas. Si todavía no existen, siembra primero el histórico ML con el
    servicio ya aprobado (también sin cuentas).
  * No toca el estado contable de ninguna factura: las nuevas quedan emitidas
    y los puntajes son solo sugerencias.
  * Los puntajes y motivos salen de ``app.ml.evaluacion.combinada``: Isolation
    Forest real más las reglas reales. Ningún número se escribe a mano.
  * Idempotente por ``clave_idempotencia`` del pedido (``MLANOM-NN``).
  * ``--limpiar`` borra SOLO las facturas marcadas con ``DEMO-ANOMALIAS-ML``
    y sus pedidos/líneas/auditoría de revisión asociados.
"""

from __future__ import annotations

import argparse
import calendar
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session, selectinload  # noqa: E402

from app.db.session import get_session_local  # noqa: E402
from app.ml.evaluacion import combinada  # noqa: E402
from app.ml.features.anomalias import rasgos_de_facturas  # noqa: E402
from app.models.catalogo import (  # noqa: E402
    ClienteB2B,
    EstadoPedido,
    LineaPedidoB2B,
    PedidoB2B,
    Producto,
    TipoEmpaque,
)
from app.models.facturacion import (  # noqa: E402
    CobrarPor,
    CondicionPago,
    EstadoFactura,
    Factura,
    LineaFactura,
)
from app.models.inventario import Inventario  # noqa: E402
from app.models.ml_revision import RevisionAnomalia  # noqa: E402
from app.services.seed_historico_ml import sembrar_historico  # noqa: E402
from app.services.serie import siguiente_numero_factura, siguiente_numero_oc  # noqa: E402
from app.services.verificacion import generar_codigo_verificacion  # noqa: E402

MARCA = "DEMO-ANOMALIAS-ML"
PREFIJO_CLAVE = "MLANOM-"
CENTAVO = Decimal("0.01")
ITBMS = Decimal("0.07")

# 16 anomalías + 2 controles normales. Cada caso describe la señal que se
# quiere provocar; el puntaje lo decide el modelo, nunca esta tabla.
CASOS: tuple[dict[str, Any], ...] = (
    {"tipo": "monto_alto", "factor_monto": 12},
    {"tipo": "monto_alto", "factor_monto": 9},
    {"tipo": "monto_alto", "factor_monto": 15},
    {"tipo": "monto_alto", "factor_monto": 8},
    {"tipo": "serie_repetida", "serie_repetida": True},
    {"tipo": "serie_repetida", "serie_repetida": True},
    {"tipo": "cantidad_atipica", "cantidad": 60},
    {"tipo": "cantidad_atipica", "cantidad": 48},
    {"tipo": "cantidad_atipica", "cantidad": 72},
    {"tipo": "descuento_inusual", "descuento": "45"},
    {"tipo": "descuento_inusual", "descuento": "52"},
    {"tipo": "descuento_inusual", "descuento": "38"},
    {"tipo": "pedido_fuera_de_patron", "lineas": 10},
    {"tipo": "pedido_fuera_de_patron", "lineas": 15},
    {"tipo": "pedido_fuera_de_patron", "lineas": 20},
    {"tipo": "mixto", "factor_monto": 10, "descuento": "41", "cantidad": 40},
    {"tipo": "control_normal", "control": True},
    {"tipo": "control_normal", "control": True},
)


@dataclass
class Resumen:
    creadas: int = 0
    ya_existian: int = 0
    marcadas: int = 0
    sin_marcar: list[str] = field(default_factory=list)
    por_tipo: Counter[str] = field(default_factory=Counter)
    borradas: int = 0
    pedidos_borrados: int = 0
    lineas_borradas: int = 0

    def lineas(self) -> list[str]:
        salida = [
            f"Facturas demo creadas: {self.creadas} (ya existían: {self.ya_existian}).",
            f"Sugerencias marcadas: {self.marcadas}.",
            f"Sin marcar: {len(self.sin_marcar)}"
            + (f" ({', '.join(self.sin_marcar)})" if self.sin_marcar else "")
            + ".",
        ]
        for tipo, cantidad in sorted(self.por_tipo.items()):
            salida.append(f"  {tipo}: {cantidad} facturas.")
        if self.borradas or self.pedidos_borrados:
            salida.append(
                f"Limpieza: {self.borradas} facturas, {self.pedidos_borrados} pedidos "
                f"y {self.lineas_borradas} líneas borradas (solo demo)."
            )
        return salida


def _empresas(db: Session) -> list[ClienteB2B]:
    empresas = list(
        db.scalars(
            select(ClienteB2B)
            .where(ClienteB2B.ruc.like("ML-HIST-%"), ClienteB2B.activo.is_(True))
            .order_by(ClienteB2B.ruc)
        ).all()
    )
    if len(empresas) < 3:
        # El servicio histórico ya es idempotente y no crea cuentas.
        sembrar_historico(db)
        db.flush()
        empresas = list(
            db.scalars(
                select(ClienteB2B)
                .where(
                    ClienteB2B.ruc.like("ML-HIST-%"), ClienteB2B.activo.is_(True)
                )
                .order_by(ClienteB2B.ruc)
            ).all()
        )
    if len(empresas) < 3:
        raise RuntimeError(
            "No hay empresas ML-HIST-* suficientes para la demostración."
        )
    return empresas


def _productos(db: Session) -> list[Producto]:
    productos = list(
        db.scalars(
            select(Producto)
            .join(Inventario, Inventario.producto_id == Producto.id)
            .where(Producto.estado_activo.is_(True), Inventario.existencias > 0)
            .order_by(Producto.id)
        ).all()
    )
    if len(productos) < 2:
        raise RuntimeError("Se necesitan al menos 2 productos activos con stock.")
    return productos


def _fecha(indice: int, ahora: datetime) -> date:
    """Dentro de los tres meses ya existentes: no alarga la serie mensual."""
    atras = 2 - (indice % 3)
    anio, mes = ahora.year, ahora.month - atras
    while mes <= 0:
        mes += 12
        anio -= 1
    ultimo = min(calendar.monthrange(anio, mes)[1], ahora.day if atras == 0 else 28)
    dia = 2 + (indice * 3) % max(1, ultimo - 2)
    return date(anio, mes, dia)


def _cesta(
    productos: list[Producto], indice: int, caso: dict[str, Any]
) -> list[tuple[Producto, int, Decimal]]:
    # Los controles usan los productos más baratos, una unidad y dos líneas:
    # así ninguna regla salta por monto, cantidad ni número de líneas.
    if caso.get("control"):
        baratos = sorted(productos, key=lambda producto: Decimal(str(producto.precio_caja or 0)))
        return [(baratos[0], 1, Decimal("0")), (baratos[1], 1, Decimal("0"))]

    cantidad_base = 1 + (indice % 3)
    cantidad = int(caso.get("cantidad") or cantidad_base)
    total_lineas = int(caso.get("lineas") or 3 + (indice % 3))
    descuento = Decimal(str(caso.get("descuento") or "0"))
    return [
        (
            productos[(indice * 2 + orden) % len(productos)],
            cantidad if orden == 0 else max(1, cantidad_base),
            descuento if orden == 0 else Decimal("0"),
        )
        for orden in range(total_lineas)
    ]


def _lineas_y_totales(
    cesta: list[tuple[Producto, int, Decimal]], factor: int
) -> tuple[list[dict[str, Any]], Decimal, Decimal, Decimal, Decimal]:
    lineas: list[dict[str, Any]] = []
    subtotal = Decimal("0.00")
    gravada = Decimal("0.00")
    exenta = Decimal("0.00")
    for orden, (producto, cantidad, descuento_pct) in enumerate(cesta):
        precio = Decimal(str(producto.precio_caja or 0))
        bruto = (precio * cantidad * factor).quantize(CENTAVO)
        monto = (
            bruto * (Decimal("1") - descuento_pct / Decimal("100"))
        ).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        es_gravada = bool(producto.aplica_itbms)
        subtotal += monto
        if es_gravada:
            gravada += monto
        else:
            exenta += monto
        lineas.append(
            {
                "producto": producto,
                "orden": orden,
                "cantidad": cantidad,
                "precio_unitario": precio,
                "descuento_pct": descuento_pct,
                "monto": monto,
                "gravada": es_gravada,
            }
        )
    itbms = (gravada * ITBMS).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    return lineas, subtotal, gravada, exenta, itbms


def _historial(db: Session, excluir: set[int]) -> list[Any]:
    facturas = db.scalars(
        select(Factura)
        .options(selectinload(Factura.lineas))
        .order_by(Factura.id)
        .limit(500)
    ).all()
    return rasgos_de_facturas([f for f in facturas if f.id not in excluir])


def _crear(db: Session, resumen: Resumen, ahora: datetime) -> None:
    empresas = _empresas(db)
    productos = _productos(db)
    ids_demo: set[int] = set(
        db.scalars(
            select(Factura.id).where(Factura.notas.like(f"%{MARCA}%"))
        ).all()
    )
    historial = _historial(db, ids_demo)

    for indice, caso in enumerate(CASOS, start=1):
        clave = f"{PREFIJO_CLAVE}{indice:02d}"
        pedido = db.scalar(
            select(PedidoB2B).where(PedidoB2B.clave_idempotencia == clave)
        )
        if pedido is not None and pedido.factura_generada_id is not None:
            resumen.ya_existian += 1
            continue

        empresa = empresas[(indice - 1) % len(empresas)]
        fecha = _fecha(indice, ahora)
        factor = 1 if caso.get("control") else int(caso.get("factor_monto") or 1)
        cesta = _cesta(productos, indice, caso)
        lineas, subtotal, gravada, exenta, itbms = _lineas_y_totales(cesta, factor)
        total = (subtotal + itbms).quantize(CENTAVO)

        if pedido is None:
            creado = datetime.combine(fecha, time(12, 0), tzinfo=timezone.utc)
            pedido = PedidoB2B(
                cliente_id=empresa.id,
                estado=EstadoPedido.FACTURADO,
                total_estimado=total,
                notas=f"{MARCA} · pedido de demostración",
                clave_idempotencia=clave,
                fecha_creacion=creado,
                fecha_actualizacion=creado,
            )
            db.add(pedido)
            db.flush()
            for linea in lineas:
                db.add(
                    LineaPedidoB2B(
                        pedido_id=pedido.id,
                        producto_id=linea["producto"].id,
                        tipo_empaque=TipoEmpaque.CAJA,
                        cantidad=linea["cantidad"],
                        subtotal=linea["monto"],
                        orden=linea["orden"],
                    )
                )

        numero = siguiente_numero_factura(db, fecha.year)
        creado = datetime.combine(fecha, time(12, 30), tzinfo=timezone.utc)
        factura = Factura(
            numero_serie=numero,
            codigo_verificacion=generar_codigo_verificacion(
                numero, total, empresa.ruc
            ),
            fecha=fecha,
            cliente_id=empresa.id,
            cliente_nombre=empresa.nombre_empresa,
            cliente_ruc=empresa.ruc,
            mostrar_ruc=True,
            cliente_direccion=empresa.direccion,
            cliente_telefono=empresa.telefono,
            cliente_correo=empresa.email_contacto,
            sucursal=empresa.sucursal,
            orden_compra=siguiente_numero_oc(db, fecha.year),
            condicion_pago=CondicionPago.CONTADO,
            portes=Decimal("0.00"),
            notas=f"{MARCA} · {caso['tipo']} · no es una operación real",
            subtotal=subtotal,
            descuento_total=Decimal("0.00"),
            base_gravada=gravada,
            base_exenta=exenta,
            itbms=itbms,
            total=total,
            estado=EstadoFactura.EMITIDA,
            fecha_creacion=creado,
        )
        db.add(factura)
        db.flush()
        for linea in lineas:
            producto = linea["producto"]
            db.add(
                LineaFactura(
                    factura_id=factura.id,
                    orden=linea["orden"],
                    descripcion=producto.nombre[:300],
                    codigo_barras=producto.codigo_barras,
                    categoria=producto.categoria.nombre[:120]
                    if producto.categoria is not None
                    else None,
                    cantidad=linea["cantidad"],
                    precio_unitario=linea["precio_unitario"],
                    precio_unidad=producto.precio_unidad,
                    descuento_pct=linea["descuento_pct"],
                    gravada=linea["gravada"],
                    unidades_por_caja=producto.unidades_por_caja or 1,
                    cobrar_por=CobrarPor.CAJA,
                    monto=linea["monto"],
                    producto_id=producto.id,
                )
            )
        pedido.factura_generada_id = factura.id
        db.flush()

        # Evaluación real: la señal de serie repetida se pasa como rasgo porque
        # la base exige numero_serie único y no se puede duplicar en la BD.
        resultado = combinada.evaluar(
            factura,
            historial,
            serie_repetida=bool(caso.get("serie_repetida", False)),
        )
        factura.puntaje_anomalia = resultado["puntaje"]
        factura.motivo_anomalia = resultado["motivo"]
        factura.en_revision = resultado["en_revision"]

        resumen.creadas += 1
        resumen.por_tipo[caso["tipo"]] += 1
        if resultado["en_revision"]:
            resumen.marcadas += 1
        else:
            resumen.sin_marcar.append(
                f"{numero} ({caso['tipo']}, {resultado['puntaje']}/100)"
            )
        # El siguiente caso ya puede ver a esta factura en su histórico.
        from app.ml.features.anomalias import rasgos_de_factura

        historial.append(rasgos_de_factura(factura))
        db.flush()

    db.commit()


def _limpiar(db: Session, resumen: Resumen) -> None:
    facturas = list(
        db.scalars(
            select(Factura)
            .where(Factura.notas.like(f"%{MARCA}%"))
            .options(selectinload(Factura.lineas))
        ).all()
    )
    ids = [int(factura.id) for factura in facturas]
    if ids:
        db.query(RevisionAnomalia).filter(
            RevisionAnomalia.factura_id.in_(ids)
        ).delete(synchronize_session=False)
        resumen.lineas_borradas = db.query(LineaFactura).filter(
            LineaFactura.factura_id.in_(ids)
        ).delete(synchronize_session=False)
        pedidos = list(
            db.scalars(
                select(PedidoB2B).where(PedidoB2B.factura_generada_id.in_(ids))
            ).all()
        )
        ids_pedidos = [int(pedido.id) for pedido in pedidos]
        if ids_pedidos:
            resumen.lineas_borradas += db.query(LineaPedidoB2B).filter(
                LineaPedidoB2B.pedido_id.in_(ids_pedidos)
            ).delete(synchronize_session=False)
            resumen.pedidos_borrados = db.query(PedidoB2B).filter(
                PedidoB2B.id.in_(ids_pedidos)
            ).delete(synchronize_session=False)
        resumen.borradas = db.query(Factura).filter(Factura.id.in_(ids)).delete(
            synchronize_session=False
        )
    db.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limpiar", action="store_true", help="borra solo las facturas demo de este script"
    )
    args = parser.parse_args(argv)

    db = get_session_local()()
    resumen = Resumen()
    try:
        if args.limpiar:
            _limpiar(db, resumen)
        else:
            _crear(db, resumen, datetime.now(timezone.utc))
    finally:
        db.close()
    for linea in resumen.lineas():
        print(linea)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
