"""Siembra datos demo para probar las recomendaciones de arranque en frío.

Uso:
    python -m app.cli.seed_demo_recomendaciones [--sector tecnologia] [--simular]

No pide ni guarda contraseñas. Los datos se marcan con RUC `DEMO-FRIO-*`.
"""
from __future__ import annotations

import argparse
import sys

from app.db.session import get_session_local
from app.services.seed_demo_recomendaciones import SECTORES_DEMO, sembrar_demo


def main(argv: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(
        description="Carga empresas y pedidos demo para el arranque en frío."
    )
    analizador.add_argument(
        "--sector",
        action="append",
        choices=SECTORES_DEMO,
        help="Sector a sembrar; se puede repetir. Por defecto, todos.",
    )
    analizador.add_argument(
        "--simular", action="store_true", help="Muestra el plan sin escribir."
    )
    argumentos = analizador.parse_args(argv)

    sectores = argumentos.sector or list(SECTORES_DEMO)
    db = get_session_local()()
    try:
        resumen = sembrar_demo(db, sectores=sectores)
        if argumentos.simular:
            db.rollback()
        else:
            db.commit()
    except Exception as exc:
        db.rollback()
        print(
            f"No se pudo sembrar la demo de recomendaciones: {exc}", file=sys.stderr
        )
        return 1
    finally:
        db.close()

    for linea in resumen.lineas():
        print(linea)
    return 0


if __name__ == "__main__":
    sys.exit(main())
