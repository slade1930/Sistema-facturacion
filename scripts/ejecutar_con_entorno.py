"""Carga .env.local y ejecuta un comando, con variables de prueba opcionales.

Uso:
  python scripts/ejecutar_con_entorno.py KEY=VAL ... -- comando [args...]

Los valores se pasan por entorno, nunca se imprimen. Sirve para apuntar
Alembic o un script a la base de pruebas sin tocar .env.local.
"""

import os
import sys
from pathlib import Path

raiz = Path(__file__).resolve().parents[1]
archivo = raiz / ".env.local"
if not archivo.exists():
    raise SystemExit("Falta .env.local en la raíz del proyecto")

for linea in archivo.read_text(encoding="utf-8").splitlines():
    if "=" in linea and not linea.lstrip().startswith("#"):
        clave, valor = linea.split("=", 1)
        os.environ[clave.strip()] = valor.strip()

if "--" not in sys.argv:
    raise SystemExit("Uso: ejecutar_con_entorno.py KEY=VAL ... -- comando [args...]")

indice = sys.argv.index("--")
for argumento in sys.argv[1:indice]:
    if "=" not in argumento:
        raise SystemExit(f"Variable inválida: {argumento}")
    clave, valor = argumento.split("=", 1)
    os.environ[clave] = valor

comando = sys.argv[indice + 1 :]
if not comando:
    raise SystemExit("Falta el comando después de --")

os.execvp(comando[0], comando)
