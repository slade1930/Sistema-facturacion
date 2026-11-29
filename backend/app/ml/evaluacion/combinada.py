"""Evaluación conjunta: Isolation Forest + reglas, sin escribir puntajes a mano.

El modelo pone la señal estadística y las reglas explican el motivo en español.
La combinación es conservadora: se queda con el mayor de los dos puntajes y
nunca cambia `Factura.estado`. La siembra de demostración usa esta misma
función para que el resultado sea reproducible con el modelo real.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.ml.features.anomalias import RasgosFactura
from app.ml.modelos import anomalias as modelo
from app.ml.reglas import anomalias as reglas


def evaluar(
    factura: Any,
    historial: list[RasgosFactura],
    *,
    serie_repetida: bool = False,
) -> dict[str, Any]:
    """Devuelve puntaje, motivo y bandera de revisión calculados.

    Sin artefacto del modelo se usan solo las reglas; con él se combina la
    predicción real con los hallazgos. Los datos de entrada nunca se escriben.
    """
    rasgos = modelo.desde_factura(factura, serie_repetida=serie_repetida)
    prediccion = modelo.predecir(rasgos)
    puntaje_modelo = (
        round(float(prediccion.puntaje) * 100, 2) if prediccion is not None else 0.0
    )
    hallazgos = reglas.evaluar_factura(rasgos, historial)
    puntaje_reglas = int(hallazgos.puntaje)
    puntaje = round(max(puntaje_modelo, float(puntaje_reglas)), 2)
    en_revision = bool(
        (prediccion is not None and prediccion.en_revision) or puntaje_reglas > 0
    )

    partes: list[str] = []
    if prediccion is not None:
        accion = "Sugiere revisión" if prediccion.en_revision else "No sugiere revisión"
        partes.append(
            f"{accion}: Isolation Forest dio {puntaje_modelo:.2f}/100 "
            f"(umbral {modelo.UMBRAL_REVISION * 100:.2f}/100)."
        )
    for hallazgo in hallazgos.hallazgos:
        partes.append(hallazgo.motivo)
    motivo = " ".join(partes) if partes else "Sin señales que sugieran revisión."

    return {
        "puntaje": Decimal(str(puntaje)),
        "motivo": motivo[:1000],
        "en_revision": en_revision,
        "modelo": modelo.NOMBRE_PUBLICO if prediccion is not None else None,
        "reglas": [hallazgo.regla for hallazgo in hallazgos.hallazgos],
    }


__all__ = ["evaluar"]
