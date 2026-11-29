"""Reglas base de anomalías: sin modelo entrenado, solo reglas simples.

Cada regla recibe los rasgos de UNA factura (y el historial si lo necesita) y
devuelve un Hallazgo si salta, o None si no. Trabajan con datos en memoria.
El ML sugiere: nada de esto bloquea ni anula una factura.
"""
from dataclasses import dataclass
from decimal import Decimal

from app.ml.features.anomalias import RasgosFactura, clientes_coinciden

# Umbrales de las reglas base. Se cambian aquí, en un solo lugar.
PERCENTIL_MONTO = 95
MIN_HISTORIAL_MONTO = 20  # con menos facturas, el percentil no es confiable
UMBRAL_DESCUENTO_PCT = Decimal("30")
UMBRAL_ANULACIONES = 3
PUNTAJE_MAXIMO = 100


@dataclass(frozen=True)
class Hallazgo:
    regla: str
    motivo: str
    peso: int  # cuántos puntos (de 100) suma esta regla


def percentil(valores, p):
    """Percentil p (0-100) por interpolación lineal. Sin librerías externas."""
    if not valores:
        raise ValueError("No hay valores para calcular el percentil.")
    ordenados = sorted(valores)
    posicion = (len(ordenados) - 1) * Decimal(p) / Decimal(100)
    abajo = int(posicion)
    arriba = min(abajo + 1, len(ordenados) - 1)
    fraccion = posicion - abajo
    return ordenados[abajo] + (ordenados[arriba] - ordenados[abajo]) * fraccion


def regla_monto_alto(factura: RasgosFactura, historial: list[RasgosFactura]):
    """Salta si el total supera el percentil alto del historial."""
    if len(historial) < MIN_HISTORIAL_MONTO:
        return None  # sin evaluar: no hay historial suficiente
    limite = percentil([f.total for f in historial], PERCENTIL_MONTO)
    if factura.total > limite:
        return Hallazgo(
            regla="monto_alto",
            motivo=f"Total {factura.total} supera el percentil {PERCENTIL_MONTO} ({limite:.2f}).",
            peso=40,
        )
    return None


def regla_descuento_alto(factura: RasgosFactura):
    """Salta si alguna línea tiene un descuento por encima del umbral."""
    if factura.descuento_max_pct > UMBRAL_DESCUENTO_PCT:
        return Hallazgo(
            regla="descuento_alto",
            motivo=f"Descuento de {factura.descuento_max_pct}% supera el {UMBRAL_DESCUENTO_PCT}%.",
            peso=25,
        )
    return None


def regla_duplicado(factura: RasgosFactura, historial: list[RasgosFactura]):
    """Salta si otra factura tiene el mismo cliente, fecha y total."""
    for otra in historial:
        if (
            otra.factura_id != factura.factura_id
            and clientes_coinciden(otra.cliente, factura.cliente)
            and otra.fecha == factura.fecha
            and otra.total == factura.total
        ):
            return Hallazgo(
                regla="duplicado",
                motivo=f"Misma fecha, cliente y total que la factura {otra.factura_id}.",
                peso=30,
            )
    return None


def regla_anulaciones_repetidas(factura: RasgosFactura, historial: list[RasgosFactura]):
    """Salta si la factura está anulada y su cliente acumula muchas anulaciones."""
    if not factura.anulada:
        return None
    otras = sum(
        1
        for otra in historial
        if otra.factura_id != factura.factura_id
        and clientes_coinciden(otra.cliente, factura.cliente)
        and otra.anulada
    )
    total = otras + 1  # la propia factura también cuenta
    if total >= UMBRAL_ANULACIONES:
        return Hallazgo(
            regla="anulaciones_repetidas",
            motivo=f"El cliente acumula {total} facturas anuladas.",
            peso=20,
        )
    return None


def regla_serie_repetida(factura):
    """Salta cuando el propio modelo ya marcó el número de serie repetido."""
    if not getattr(factura, "serie_repetida", False):
        return None
    serie = str(getattr(factura, "numero_serie", "") or "factura")
    return Hallazgo(
        regla="serie_repetida",
        motivo=f"El número de serie {serie} ya aparece en otra factura.",
        peso=25,
    )


def regla_cantidad_atipica(factura, historial):
    """Cantidades mucho mayores que el patrón del cliente."""
    cantidad = getattr(factura, "cantidad_total", None)
    valores = [
        getattr(otra, "cantidad_total", None)
        for otra in historial
        if getattr(otra, "cantidad_total", None) is not None
    ]
    if cantidad is None or len(valores) < MIN_HISTORIAL_MONTO:
        return None
    media = sum(valores, Decimal("0")) / len(valores)
    if media > 0 and cantidad > media * 3:
        return Hallazgo(
            regla="cantidad_atipica",
            motivo=(
                f"Cantidad total {cantidad} supera tres veces la media "
                f"del histórico ({media:.2f})."
            ),
            peso=20,
        )
    return None


def regla_pedido_fuera_de_patron(factura, historial):
    """Pedidos con muchas más líneas de lo habitual para ese cliente."""
    lineas = getattr(factura, "lineas_count", None)
    valores = [
        getattr(otra, "lineas_count", None)
        for otra in historial
        if getattr(otra, "lineas_count", None) is not None
    ]
    if lineas is None or len(valores) < MIN_HISTORIAL_MONTO:
        return None
    if lineas > max(valores) + 2:
        return Hallazgo(
            regla="pedido_fuera_de_patron",
            motivo=(
                f"El pedido tiene {lineas} líneas, más de las que "
                f"aparecen en el histórico (máximo {max(valores)})."
            ),
            peso=15,
        )
    return None


@dataclass(frozen=True)
class ResultadoAnomalia:
    factura_id: int
    puntaje: int  # de 0 a 100
    hallazgos: list[Hallazgo]


def evaluar_factura(factura: RasgosFactura, historial: list[RasgosFactura]) -> ResultadoAnomalia:
    """Corre las cuatro reglas y suma los pesos de las que saltan (tope 100)."""
    resultados = [
        regla_monto_alto(factura, historial),
        regla_descuento_alto(factura),
        regla_duplicado(factura, historial),
        regla_anulaciones_repetidas(factura, historial),
        regla_serie_repetida(factura),
        regla_cantidad_atipica(factura, historial),
        regla_pedido_fuera_de_patron(factura, historial),
    ]
    hallazgos = [h for h in resultados if h is not None]
    puntaje = min(sum(h.peso for h in hallazgos), PUNTAJE_MAXIMO)
    return ResultadoAnomalia(
        factura_id=factura.factura_id,
        puntaje=puntaje,
        hallazgos=hallazgos,
    )