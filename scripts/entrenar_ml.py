#!/usr/bin/env python3
"""Entrena los modelos de ML desde la base configurada en el entorno.

Uso recomendado (nunca pongas secretos en el código):
  python scripts/ejecutar_con_entorno.py -- \
    python scripts/entrenar_ml.py --modelos anomalias,pronostico

Por defecto entrena los cuatro modelos. Los artefactos se guardan en
`backend/ml_models/`, ignorado por Git. No modifica facturas ni estados.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services import ml_entrenamiento  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--modelos",
        default="",
        help="Lista separada por comas: anomalias,pronostico,recomendaciones,asistente",
    )
    args = parser.parse_args(argv)
    modelos = [parte.strip() for parte in args.modelos.split(",") if parte.strip()]
    try:
        resultado = ml_entrenamiento.entrenar_todos(modelos or None)
    except (RuntimeError, ValueError) as error:
        print(json.dumps({"entrenado": False, "error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps({"entrenado": True, "modelos": resultado}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
