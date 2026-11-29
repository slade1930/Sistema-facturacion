"""Estado de los artefactos de ML y caché corta de la interfaz.

No reentrena ni reescribe modelos: solo lee los archivos de
`backend/ml_models/` y un sidecar JSON con la fecha y las métricas del
último entrenamiento. Los artefactos siguen fuera de Git.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.ml.inferencia import cargador

ARCHIVO_METADATOS = cargador.CARPETA_MODELOS / "metadatos_entrenamientos.json"

MODELOS: dict[str, dict[str, str]] = {
    "anomalias": {
        "archivo": "anomalias.pkl",
        "nombre": "anomalias-isolation-forest",
        "fuente": "Isolation Forest",
        "etiqueta": "Anomalías",
    },
    "pronostico": {
        "archivo": "pronostico_lstm.pt",
        "nombre": "pronostico_lstm.pt",
        "fuente": "LSTM + SARIMAX/Holt-Winters",
        "etiqueta": "Pronóstico",
    },
    "recomendaciones": {
        "archivo": "recomendaciones.pt",
        "nombre": "recomendaciones_autoencoder",
        "fuente": "Autoencoder PyTorch",
        "etiqueta": "Recomendaciones",
    },
    "asistente": {
        "archivo": "asistente.pt",
        "nombre": "asistente-red-local",
        "fuente": "Red local de intenciones",
        "etiqueta": "Asistente",
    },
}

_CANDADO = threading.RLock()
_CACHE: dict[str, tuple[float, Any]] = {}
METRICAS_PUBLICAS = (
    "hit_rate",
    "precision_at_k",
    "mae",
    "rmse",
    "smape",
    "umbral",
    "facturas",
    "clientes",
    "productos",
    "cestas",
    "frases",
)


def _leer_metadatos() -> dict[str, Any]:
    try:
        datos = json.loads(ARCHIVO_METADATOS.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def registrar_entrenamiento(
    clave: str,
    *,
    metricas: dict[str, Any] | None = None,
    detalles: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Escribe la fecha y las métricas de un modelo ya entrenado."""
    if clave not in MODELOS:
        raise ValueError(f"Modelo desconocido: {clave}")
    with _CANDADO:
        datos = _leer_metadatos()
        registro = {
            "entrenado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "metricas": _metricas_publicas(metricas or {}),
            "detalles": detalles or {},
        }
        datos[clave] = registro
        ARCHIVO_METADATOS.parent.mkdir(parents=True, exist_ok=True)
        temporal = ARCHIVO_METADATOS.with_suffix(".tmp")
        temporal.write_text(
            json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(temporal, ARCHIVO_METADATOS)
        _CACHE.clear()
        return registro


def _metricas_publicas(metricas: dict[str, Any]) -> dict[str, Any]:
    salida: dict[str, Any] = {}
    for clave, valor in metricas.items():
        if clave in METRICAS_PUBLICAS or any(
            clave.startswith(prefijo) for prefijo in ("mae_", "hit_rate@", "precision@")
        ):
            try:
                salida[clave] = round(float(valor), 4)
            except (TypeError, ValueError):
                salida[clave] = valor
    return salida


def estado_modelos() -> list[dict[str, Any]]:
    """ Uno por modelo: entrenado, fecha, fuente y métricas disponibles. """
    metadatos = _leer_metadatos()
    salida = []
    for clave, info in MODELOS.items():
        ruta = cargador.cargar_modelo(info["archivo"])
        entrenado = ruta is not None
        fecha = ""
        if entrenado:
            fecha = datetime.fromtimestamp(
                ruta.stat().st_mtime, tz=timezone.utc
            ).isoformat(timespec="seconds")
        registro = metadatos.get(clave) or {}
        salida.append(
            {
                "clave": clave,
                "nombre": info["nombre"],
                "fuente": info["fuente"],
                "etiqueta": info["etiqueta"],
                "entrenado": entrenado,
                "entrenado_en": registro.get("entrenado_en") or fecha,
                "metricas": registro.get("metricas") or {},
            }
        )
    return salida


def modelo_disponible(clave: str) -> bool:
    info = MODELOS.get(clave)
    return bool(info and cargador.cargar_modelo(info["archivo"]) is not None)


def con_cache(clave: str, segundos: int, productor: Callable[[], Any]) -> Any:
    """Cachea un resultado por unos minutos; nada de recalcular por carga."""
    ahora = time.monotonic()
    with _CANDADO:
        guardado = _CACHE.get(clave)
        if guardado and guardado[0] > ahora:
            return guardado[1]
    valor = productor()
    with _CANDADO:
        _CACHE[clave] = (ahora + segundos, valor)
    return valor


def invalidar_cache() -> None:
    with _CANDADO:
        _CACHE.clear()


def fecha_legible(valor: str | None) -> str:
    """Fecha ISO UTC en texto simple para la interfaz."""
    if not valor:
        return "sin fecha de entrenamiento"
    try:
        momento = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        return momento.strftime("%d/%m/%Y %H:%M UTC")
    except ValueError:
        return str(valor)


__all__ = [
    "MODELOS",
    "con_cache",
    "estado_modelos",
    "fecha_legible",
    "invalidar_cache",
    "modelo_disponible",
    "registrar_entrenamiento",
]
