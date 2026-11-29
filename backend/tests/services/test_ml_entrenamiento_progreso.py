"""Progreso real, serie corta y conservación del modelo anterior.

No escriben artefactos de producción: usan un directorio temporal y un job en
memoria. El objetivo es demostrar el comportamiento con un fallo real, no con
una respuesta inventada por la prueba.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import ml_entrenamiento


def _trabajo(job_id: str, clave: str = "asistente") -> dict:
    return {
        "job_id": job_id,
        "estado": "en curso",
        "modelos": [clave],
        "pasos": [
            {
                "clave": clave,
                "estado": "pendiente",
                "detalle": "En cola",
                "progreso": 0,
                "epoca": None,
                "total_epocas": None,
                "perdida": None,
            }
        ],
        "progreso": 0,
        "etapa": "En cola",
        "detalle": "Preparando el reentrenamiento…",
        "resultado": None,
        "error": None,
        "cancelado": False,
        "aviso_bloqueo": False,
        "iniciado_en": "2026-11-28T12:00:00+00:00",
        "actualizado_en": "2026-11-28T12:00:00+00:00",
        "finalizado_en": None,
    }


@pytest.fixture
def sin_base(monkeypatch: pytest.MonkeyPatch):
    """El progreso se observa en memoria; la tabla no participa en estas pruebas."""
    monkeypatch.setattr(ml_entrenamiento, "_sincronizar", lambda job_id: None)
    ml_entrenamiento._TRABAJOS.clear()
    yield
    ml_entrenamiento._TRABAJOS.clear()
    ml_entrenamiento._CANCELADOS.clear()


def test_progreso_es_monotonico_y_termina_en_cien(sin_base) -> None:
    trabajo = _trabajo("job-progreso")
    ml_entrenamiento._TRABAJOS["job-progreso"] = trabajo
    paso = ml_entrenamiento.ProgresoPaso("job-progreso", "asistente", 0, 100)

    vistos = []
    for fraccion in (0.1, 0.3, 0.7, 1.0):
        paso.fase("Entrenando", f"Época {int(fraccion * 10)} de 10", fraccion)
        vistos.append(ml_entrenamiento.estado("job-progreso")["progreso"])
    assert vistos == sorted(vistos)
    assert vistos[-1] == 100

    ml_entrenamiento._marcar("job-progreso", "asistente", "completado", "Listo")
    final = ml_entrenamiento.estado("job-progreso")
    assert final["estado"] == "completado"
    assert final["progreso"] == 100
    assert final["pasos"][0]["estado"] == "completado"


def test_serie_corta_se_omite_sin_sobrescribir_modelo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ml_entrenamiento.pronostico_api,
        "_serie_desde_db",
        lambda db, producto_id: ([f"2026-{mes:02d}" for mes in range(1, 11)], [10.0] * 10),
    )

    def no_debia_entrenar(*args, **kwargs):
        raise AssertionError("Con 10 meses no se debe entrenar ni validar")

    monkeypatch.setattr(
        ml_entrenamiento.modelo_pronostico, "entrenar_modelo", no_debia_entrenar
    )
    monkeypatch.setattr(
        ml_entrenamiento.modelo_pronostico, "guardar_modelo", no_debia_entrenar
    )

    resultado = ml_entrenamiento._entrenar_pronostico(None)
    assert resultado["estado"] == "omitido"
    assert resultado["meses"] == 10
    assert "Se conserva el modelo anterior" in resultado["detalle"]


def test_fallo_real_conserva_el_modelo_anterior(
    monkeypatch: pytest.MonkeyPatch, sin_base, tmp_path: Path
) -> None:
    original = tmp_path / "asistente.pt"
    original.write_bytes(b"modelo-anterior")
    monkeypatch.setattr(
        ml_entrenamiento.ml_estado, "ARCHIVO_METADATOS", tmp_path / "metadatos.json"
    )
    monkeypatch.setattr(
        ml_entrenamiento, "ARCHIVOS_POR_MODELO", {"asistente": ("asistente.pt",)}
    )
    monkeypatch.setattr(ml_entrenamiento.ml_estado, "invalidar_cache", lambda: None)
    monkeypatch.setattr(
        ml_entrenamiento.logger, "exception", lambda *args, **kwargs: None
    )

    def fallar(clave: str):
        raise RuntimeError("fallo real durante el entrenamiento")

    monkeypatch.setattr(ml_entrenamiento, "entrenar_modelo", fallar)

    job_id = "job-fallo"
    ml_entrenamiento._TRABAJOS[job_id] = _trabajo(job_id)
    ml_entrenamiento.ejecutar(job_id, ["asistente"])

    assert original.read_bytes() == b"modelo-anterior"
    assert not (tmp_path / f"asistente.pt.bak-{job_id}").exists()
    final = ml_entrenamiento.estado(job_id)
    assert final["estado"] == "error"
    assert "RuntimeError" in final["pasos"][0]["detalle"]
    assert final["progreso"] == 100
    assert final["finalizado_en"] is not None


def test_respaldo_se_conserva_cuando_no_hay_omitidos(sin_base) -> None:
    trabajo = _trabajo("job-respaldo", "pronostico")
    trabajo["pasos"][0]["estado"] = "completado con respaldo"
    ml_entrenamiento._TRABAJOS["job-respaldo"] = trabajo

    ml_entrenamiento._estado_final("job-respaldo")
    final = ml_entrenamiento.estado("job-respaldo")
    assert final["estado"] == "completado con respaldo"


class _FondoFalso:
    """Captura la tarea en segundo plano sin ejecutarla."""

    def __init__(self) -> None:
        self.tareas: list[tuple[object, tuple[object, ...]]] = []

    def add_task(self, funcion: object, *args: object) -> None:
        self.tareas.append((funcion, args))


def test_iniciar_no_espera_a_la_base(sin_base, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_tocar_la_base():
        raise AssertionError("El POST no debe esperar a Neon")

    monkeypatch.setattr(ml_entrenamiento, "get_session_local", no_tocar_la_base)
    fondo = _FondoFalso()
    trabajo = ml_entrenamiento.iniciar(["asistente"], background=fondo)
    assert trabajo["job_id"]
    assert len(fondo.tareas) == 1
    assert fondo.tareas[0][0].__name__ == "_preparar"


def test_iniciar_bloquea_doble_entrenamiento(sin_base) -> None:
    ml_entrenamiento._TRABAJOS["activo"] = _trabajo("activo")
    with pytest.raises(ValueError, match="Ya hay un reentrenamiento"):
        ml_entrenamiento.iniciar(["asistente"], background=_FondoFalso())


def test_preparar_omite_si_otro_trabajo_esta_activo(
    sin_base, monkeypatch: pytest.MonkeyPatch
) -> None:
    ml_entrenamiento._TRABAJOS["bloqueado"] = _trabajo("bloqueado")
    monkeypatch.setattr(
        ml_entrenamiento,
        "hay_trabajo_activo",
        lambda *, ignorar=None: True,
    )
    ml_entrenamiento._preparar("bloqueado", ["asistente"])
    final = ml_entrenamiento.estado("bloqueado")
    assert final["estado"] == "completado con avisos"
    assert final["pasos"][0]["estado"] == "omitido"
    assert "Ya hay un reentrenamiento" in final["pasos"][0]["detalle"]
    assert final["progreso"] == 100


def test_avisos_globales_con_omitidos_no_ocultan_el_respaldo(sin_base) -> None:
    trabajo = _trabajo("job-avisos", "pronostico")
    trabajo["pasos"].append(
        {
            "clave": "asistente",
            "estado": "completado con respaldo",
            "detalle": "Serie corta",
            "progreso": 100,
            "epoca": None,
            "total_epocas": None,
            "perdida": None,
        }
    )
    trabajo["pasos"][0]["estado"] = "omitido"
    trabajo["pasos"][0]["progreso"] = 100
    ml_entrenamiento._TRABAJOS["job-avisos"] = trabajo

    ml_entrenamiento._estado_final("job-avisos")
    final = ml_entrenamiento.estado("job-avisos")
    assert final["estado"] == "completado con avisos"
    assert "completado con respaldo" in [
        paso["estado"] for paso in final["pasos"]
    ]
