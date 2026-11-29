#!/usr/bin/env bash
# Base local dedicada a pruebas. Nunca apunta a Neon ni a la base de trabajo.
# Uso: scripts/preparar_db_pruebas.sh
set -euo pipefail

CONTENEDOR="${CONTENEDOR_DB_PRUEBAS:-factura-ml-test-db}"
PUERTO="${PUERTO_DB_PRUEBAS:-55432}"
USUARIO="${USUARIO_DB_PRUEBAS:-factura}"
CLAVE="${CLAVE_DB_PRUEBAS:-factura}"
BASE="${BASE_DB_PRUEBAS:-factura_test}"
IMAGEN="${IMAGEN_DB_PRUEBAS:-postgres:16-alpine}"

if docker ps -a --format '{{.Names}}' | grep -qx "$CONTENEDOR"; then
  docker start "$CONTENEDOR" >/dev/null
else
  docker run -d --name "$CONTENEDOR" \
    -e "POSTGRES_USER=$USUARIO" \
    -e "POSTGRES_PASSWORD=$CLAVE" \
    -e "POSTGRES_DB=$BASE" \
    -p "$PUERTO:5432" "$IMAGEN" >/dev/null
fi

for _ in $(seq 1 30); do
  if docker exec "$CONTENEDOR" pg_isready -U "$USUARIO" -d "$BASE" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

docker exec "$CONTENEDOR" pg_isready -U "$USUARIO" -d "$BASE"

cat <<MENSAJE
Base de pruebas lista. Exporta antes de correr pytest:

  export TEST_DATABASE_URL="postgresql+psycopg://$USUARIO:$CLAVE@localhost:$PUERTO/$BASE"

MENSAJE
