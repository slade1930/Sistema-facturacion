"""Carga las categorías y productos base en la base compartida.

El script es idempotente: si se corre dos veces, omite lo que ya está igual
y solo actualiza lo que cambió. No borra datos creados por el equipo.

Uso:
    python scripts/seed_categorias.py
"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.db.semillas import supermercado, tecnologia, turismo  # noqa: E402
from app.db.semillas.cargador import cargar  # noqa: E402
from app.db.session import get_session_local  # noqa: E402

MODULOS = {
    "supermercado": supermercado,
    "turismo": turismo,
    "tecnologia": tecnologia,
}


def main() -> int:
    db = get_session_local()()
    try:
        for sector, modulo in MODULOS.items():
            resumen = cargar(db, sector, modulo.BLOQUES)
            if resumen.errores:
                db.rollback()
                print(f"No se pudo cargar {sector}:", file=sys.stderr)
                for error in resumen.errores:
                    print(f"  - {error}", file=sys.stderr)
                return 1
            for linea in resumen.lineas():
                print(linea)
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"No se pudo cargar el catálogo base: {exc}", file=sys.stderr)
        return 2
    finally:
        db.close()

    print("Catálogo base listo en la base compartida.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
