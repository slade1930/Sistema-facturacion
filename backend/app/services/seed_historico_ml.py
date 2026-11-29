"""Historial de demostración para que los cuatro módulos de ML tengan datos.

Crea empresas, pedidos y facturas marcados como de prueba. No crea cuentas ni
contraseñas y no mueve inventario: son datos históricos de ejemplo, no ventas
reales. Es idempotente por RUC y por `clave_idempotencia`, así que se puede
volver a ejecutar sin duplicar nada.

El servicio solo hace flush(); el commit lo hace el llamador.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogo import (
    Categoria,
    ClienteB2B,
    EstadoPedido,
    LineaPedidoB2B,
    PedidoB2B,
    Producto,
    TipoEmpaque,
)
from app.models.facturacion import (
    CobrarPor,
    CondicionPago,
    EstadoFactura,
    Factura,
    LineaFactura,
)
from app.models.inventario import Inventario
from app.services.serie import siguiente_numero_factura, siguiente_numero_oc
from app.services.verificacion import generar_codigo_verificacion

SECTORES_OBJETIVO = {
    "tecnologia": 9,
    "supermercado": 12,
    "turismo": 19,
}
SIGLAS_SECTOR = {
    "tecnologia": "TEC",
    "supermercado": "SUP",
    "turismo": "TUR",
}
PREFIJO_RUC = "ML-HIST-"
NOTA_DEMO = "Historial de demostración para los módulos de ML; no es una operación real."
PEDIDOS_POR_EMPRESA = 10
MESES_HISTORIA = 16
CENTAVO = Decimal("0.01")
ITBMS = Decimal("0.07")


@dataclass
class ResumenHistorico:
    """Resultado legible de la siembra; nunca incluye secretos."""

    empresas_creadas: int = 0
    empresas_reutilizadas: int = 0
    pedidos_creados: int = 0
    pedidos_reutilizados: int = 0
    facturas_creadas: int = 0
    lineas_pedido: int = 0
    lineas_factura: int = 0
    fechas_ajustadas: int = 0
    meses_ajustados: list[str] = field(default_factory=list)
    por_sector: dict[str, dict[str, int]] = field(default_factory=dict)
    omitidos: list[str] = field(default_factory=list)

    def lineas(self, *, simular: bool = False) -> list[str]:
        verbo = "planificadas" if simular else "creadas"
        lineas = [
            f"Empresas {verbo}: {self.empresas_creadas} "
            f"(reutilizadas: {self.empresas_reutilizadas}).",
            f"Pedidos {verbo}: {self.pedidos_creados} "
            f"(ya estaban: {self.pedidos_reutilizados}).",
            f"Facturas {verbo}: {self.facturas_creadas}.",
            f"Líneas de pedido {verbo}: {self.lineas_pedido}.",
            f"Líneas de factura {verbo}: {self.lineas_factura}.",
        ]
        if self.fechas_ajustadas:
            lineas.append(
                f"Fechas redistribuidas: {self.fechas_ajustadas} facturas "
                f"(meses: {', '.join(self.meses_ajustados) or 'ninguno'})."
            )
        for sector, conteos in sorted(self.por_sector.items()):
            lineas.append(
                f"  {sector}: {conteos['empresas']} empresas, "
                f"{conteos['pedidos']} pedidos, {conteos['facturas']} facturas."
            )
        for motivo in self.omitidos:
            lineas.append(f"  Omitido: {motivo}")
        return lineas


def _productos_con_stock(db: Session, sector: str) -> list[Producto]:
    return list(
        db.scalars(
            select(Producto)
            .join(Categoria, Categoria.id == Producto.categoria_id)
            .join(Inventario, Inventario.producto_id == Producto.id)
            .where(
                Categoria.sector == sector,
                Producto.estado_activo.is_(True),
                Inventario.existencias > 0,
            )
            .order_by(Producto.id)
        ).all()
    )


def _empresa_demo(
    db: Session, sector: str, indice: int, ahora: datetime
) -> tuple[ClienteB2B, bool]:
    sigla = SIGLAS_SECTOR[sector]
    ruc = f"{PREFIJO_RUC}{sigla}-{indice:02d}"
    empresa = db.scalar(select(ClienteB2B).where(ClienteB2B.ruc == ruc))
    if empresa is not None:
        return empresa, False

    empresa = ClienteB2B(
        nombre_empresa=f"Histórico ML {sector.title()} {indice:02d}",
        ruc=ruc,
        email_contacto=f"ml-hist-{sector}-{indice:02d}@ejemplo.invalid",
        direccion="Dirección de demostración",
        telefono="0000-0000",
        sucursal="Datos de demostración",
        sector=sector,
        activo=True,
        fecha_registro=ahora - timedelta(days=MESES_HISTORIA * 30),
    )
    db.add(empresa)
    db.flush()
    return empresa, True


def _meses_objetivo(ahora: datetime) -> list[tuple[int, int]]:
    """Los 16 meses consecutivos que terminan en el mes actual."""
    meses: list[tuple[int, int]] = []
    for meses_atras in range(MESES_HISTORIA - 1, -1, -1):
        anio, mes = ahora.year, ahora.month - meses_atras
        while mes <= 0:
            mes += 12
            anio -= 1
        meses.append((anio, mes))
    return meses


def _fecha_historica(ahora: datetime, indice: int, pedido: int) -> date:
    """Distribuye los pedidos en 16 meses corridos, sin fechas futuras.

    Cada empresa tiene 10 pedidos, así que el desplazamiento por `indice`
    hace que el conjunto de todas las empresas cubra los 16 meses.
    """
    anio, mes = _meses_objetivo(ahora)[(pedido + indice) % MESES_HISTORIA]
    ultimo_dia = calendar.monthrange(anio, mes)[1]
    dia = 1 + ((indice * 7 + pedido * 11) % min(25, ultimo_dia))
    fecha = date(anio, mes, dia)
    return min(fecha, ahora.date())


def reparar_fechas_historico(
    db: Session, *, ahora: datetime | None = None, por_mes: int = 10
) -> tuple[int, list[str]]:
    """Completa los meses sin facturas moviendo facturas demo dentro del mismo año.

    No cambia `numero_serie` ni el código de verificación: solo reubica fechas
    de los datos marcados como `ML-HIST-*`. Es idempotente: si ya hay facturas
    en los 16 meses, no hace nada.
    """
    ahora = ahora or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)

    facturas = list(
        db.scalars(
            select(Factura)
            .join(ClienteB2B, ClienteB2B.id == Factura.cliente_id)
            .where(ClienteB2B.ruc.like(f"{PREFIJO_RUC}%"))
            .order_by(Factura.id)
        ).all()
    )
    por_periodo: dict[str, list[Factura]] = {}
    for factura in facturas:
        clave = factura.fecha.strftime("%Y-%m")
        por_periodo.setdefault(clave, []).append(factura)

    claves_objetivo = [
        f"{anio:04d}-{mes:02d}" for anio, mes in _meses_objetivo(ahora)
    ]
    # Se calculan antes de mover nada: un mes recién completado no debe
    # convertirse en donante de otro mes y generar un efecto cascada.
    meses_faltantes = [clave for clave in claves_objetivo if not por_periodo.get(clave)]
    ajustadas = 0
    for clave in meses_faltantes:
        anio = int(clave[:4])
        mes = int(clave[5:])
        donantes = sorted(
            (
                (otra_clave, items)
                for otra_clave, items in por_periodo.items()
                if otra_clave not in meses_faltantes
                and int(otra_clave[:4]) == anio
                and len(items) > 1
            ),
            key=lambda par: (-len(par[1]), par[0]),
        )
        movidas = 0
        for _, items in donantes:
            while movidas < por_mes and len(items) > 1:
                factura = items.pop()
                dia = min(
                    factura.fecha.day,
                    calendar.monthrange(anio, mes)[1],
                    ahora.day if clave == ahora.strftime("%Y-%m") else 31,
                )
                nueva_fecha = date(anio, mes, dia)
                factura.fecha = nueva_fecha
                factura.fecha_creacion = datetime.combine(
                    nueva_fecha, time(12, 30), tzinfo=timezone.utc
                )
                if factura.fecha_anulacion is not None:
                    factura.fecha_anulacion = min(
                        factura.fecha_creacion + timedelta(days=2), ahora
                    )
                pedido = db.scalar(
                    select(PedidoB2B).where(
                        PedidoB2B.factura_generada_id == factura.id
                    )
                )
                if pedido is not None:
                    pedido.fecha_creacion = datetime.combine(
                        nueva_fecha, time(12, 0), tzinfo=timezone.utc
                    )
                    pedido.fecha_actualizacion = pedido.fecha_creacion
                ajustadas += 1
                movidas += 1
            if movidas >= por_mes:
                break
        if movidas:
            por_periodo.setdefault(clave, []).extend(
                [f for f in facturas if f.fecha.strftime("%Y-%m") == clave]
            )
    db.flush()
    return ajustadas, meses_faltantes


def _cesta(productos: list[Producto], indice: int, pedido: int) -> list[tuple[Producto, Decimal]]:
    """Cesta rotativa: 3 a 5 productos, con cantidades pequeñas y deterministas."""
    inicio = (indice + pedido * 3) % len(productos)
    tamano = min(3 + ((indice + pedido) % 3), len(productos))
    return [
        (
            productos[(inicio + desplazamiento) % len(productos)],
            Decimal(1 + ((indice + pedido + desplazamiento) % 3)),
        )
        for desplazamiento in range(tamano)
    ]


def _calcular_lineas(
    cesta: list[tuple[Producto, Decimal]],
) -> tuple[list[dict[str, Any]], Decimal, Decimal, Decimal]:
    """Devuelve las líneas y los totales con ITBMS del 7 % sobre lo gravado."""
    lineas: list[dict[str, Any]] = []
    subtotal = Decimal("0.00")
    base_gravada = Decimal("0.00")
    base_exenta = Decimal("0.00")
    for orden, (producto, cantidad) in enumerate(cesta):
        precio = Decimal(str(producto.precio_caja)).quantize(CENTAVO)
        monto = (precio * cantidad).quantize(CENTAVO)
        gravada = bool(producto.aplica_itbms)
        subtotal += monto
        if gravada:
            base_gravada += monto
        else:
            base_exenta += monto
        lineas.append(
            {
                "producto": producto,
                "cantidad": cantidad,
                "precio_unitario": precio,
                "monto": monto,
                "gravada": gravada,
                "orden": orden,
            }
        )
    return lineas, subtotal, base_gravada, base_exenta


def _crear_pedido(
    db: Session,
    empresa: ClienteB2B,
    cesta: list[tuple[Producto, Decimal]],
    fecha: date,
    clave: str,
    total: Decimal,
) -> PedidoB2B:
    creado_en = datetime.combine(fecha, time(12, 0), tzinfo=timezone.utc)
    pedido = PedidoB2B(
        cliente_id=empresa.id,
        estado=EstadoPedido.FACTURADO,
        total_estimado=total,
        notas=NOTA_DEMO,
        clave_idempotencia=clave,
        fecha_creacion=creado_en,
        fecha_actualizacion=creado_en,
    )
    db.add(pedido)
    db.flush()
    for linea in _calcular_lineas(cesta)[0]:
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
    db.flush()
    return pedido


def _crear_factura(
    db: Session,
    empresa: ClienteB2B,
    pedido: PedidoB2B,
    cesta: list[tuple[Producto, Decimal]],
    fecha: date,
    indice: int,
    numero_pedido: int,
) -> Factura:
    lineas, subtotal, base_gravada, base_exenta = _calcular_lineas(cesta)
    itbms = (base_gravada * ITBMS).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    total = (subtotal + itbms).quantize(CENTAVO)
    numero_serie = siguiente_numero_factura(db, fecha.year)
    codigo = generar_codigo_verificacion(numero_serie, total, empresa.ruc)
    creado_en = datetime.combine(fecha, time(12, 30), tzinfo=timezone.utc)

    anulada = (indice * 7 + numero_pedido * 3) % 47 == 0
    en_revision = not anulada and (indice * 5 + numero_pedido * 11) % 53 == 0

    factura = Factura(
        numero_serie=numero_serie,
        codigo_verificacion=codigo,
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
        condicion_pago=CondicionPago.CREDITO
        if (indice + numero_pedido) % 4 == 0
        else CondicionPago.CONTADO,
        portes=Decimal("0.00"),
        notas=NOTA_DEMO,
        subtotal=subtotal,
        descuento_total=Decimal("0.00"),
        base_gravada=base_gravada,
        base_exenta=base_exenta,
        itbms=itbms,
        total=total,
        estado=EstadoFactura.ANULADA if anulada else EstadoFactura.EMITIDA,
        en_revision=en_revision,
        puntaje_anomalia=Decimal("62.50") if en_revision else None,
        motivo_anomalia="Marcada para revisión en datos de prueba ML."
        if en_revision
        else None,
        fecha_creacion=creado_en,
        fecha_anulacion=creado_en + timedelta(days=2) if anulada else None,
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
                descuento_pct=Decimal("0.00"),
                gravada=linea["gravada"],
                unidades_por_caja=producto.unidades_por_caja or 1,
                cobrar_por=CobrarPor.CAJA,
                monto=linea["monto"],
                producto_id=producto.id,
            )
        )
    pedido.factura_generada_id = factura.id
    db.flush()
    return factura


def sembrar_historico(
    db: Session,
    *,
    sectores: Iterable[str] | None = None,
    ahora: datetime | None = None,
    simular: bool = False,
) -> ResumenHistorico:
    """Siembra el historial de ML. No hace commit (lo hace el llamador)."""
    resumen = ResumenHistorico()
    ahora = ahora or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)
    objetivo = (
        {sector: SECTORES_OBJETIVO[sector] for sector in sectores}
        if sectores is not None
        else dict(SECTORES_OBJETIVO)
    )

    for sector, cantidad in objetivo.items():
        if sector not in SECTORES_OBJETIVO:
            resumen.omitidos.append(f"{sector}: sector no contemplado en la siembra.")
            continue
        productos = _productos_con_stock(db, sector)
        if len(productos) < 2:
            resumen.omitidos.append(
                f"{sector}: se necesitan al menos 2 productos activos con stock."
            )
            continue
        conteos = {"empresas": 0, "pedidos": 0, "facturas": 0}
        for indice in range(1, cantidad + 1):
            if simular:
                conteos["empresas"] += 1
                for pedido in range(PEDIDOS_POR_EMPRESA):
                    cesta = _cesta(productos, indice, pedido)
                    conteos["pedidos"] += 1
                    conteos["facturas"] += 1
                    resumen.lineas_pedido += len(cesta)
                    resumen.lineas_factura += len(cesta)
                continue

            empresa, creada = _empresa_demo(db, sector, indice, ahora)
            if creada:
                resumen.empresas_creadas += 1
            else:
                resumen.empresas_reutilizadas += 1
            conteos["empresas"] += 1

            for numero_pedido in range(PEDIDOS_POR_EMPRESA):
                fecha = _fecha_historica(ahora, indice, numero_pedido)
                clave = f"MLHIST-{empresa.ruc}-{numero_pedido:02d}"
                cesta = _cesta(productos, indice, numero_pedido)
                lineas, subtotal, base_gravada, base_exenta = _calcular_lineas(cesta)
                itbms = (base_gravada * ITBMS).quantize(
                    CENTAVO, rounding=ROUND_HALF_UP
                )
                total = (subtotal + itbms).quantize(CENTAVO)

                pedido = db.scalar(
                    select(PedidoB2B).where(
                        PedidoB2B.cliente_id == empresa.id,
                        PedidoB2B.clave_idempotencia == clave,
                    )
                )
                if pedido is None:
                    pedido = _crear_pedido(db, empresa, cesta, fecha, clave, total)
                    resumen.pedidos_creados += 1
                    resumen.lineas_pedido += len(lineas)
                else:
                    resumen.pedidos_reutilizados += 1
                conteos["pedidos"] += 1

                if pedido.factura_generada_id is not None:
                    conteos["facturas"] += 1
                    continue
                factura = _crear_factura(
                    db,
                    empresa,
                    pedido,
                    cesta,
                    fecha,
                    indice,
                    numero_pedido,
                )
                resumen.facturas_creadas += 1
                resumen.lineas_factura += len(lineas)
                conteos["facturas"] += 1
                assert factura is not None

        if simular:
            resumen.empresas_creadas += conteos["empresas"]
            resumen.pedidos_creados += conteos["pedidos"]
            resumen.facturas_creadas += conteos["facturas"]
        resumen.por_sector[sector] = conteos

    if not simular:
        resumen.fechas_ajustadas, resumen.meses_ajustados = reparar_fechas_historico(
            db, ahora=ahora
        )

    return resumen


__all__ = ["ResumenHistorico", "reparar_fechas_historico", "sembrar_historico"]
