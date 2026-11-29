# Evidencia de las mejoras de ML (issue #98)

Rama `feature/ml-mejoras`, derivada de `feature/pantallas-ml` (PR #99 sigue abierto). Todo lo que sigue se verificó contra la API local, la base aislada `factura_test` y la base compartida de Neon; no hay secretos en este archivo ni en las capturas.

## Causas raíz encontradas

1. **Serie corta que terminaba en error.** `_serie_desde_db(db, None)` entregaba la serie completa y el código separaba los últimos 6 meses para validar. El mínimo del modelo clásico es `estacional + 2 = 14`, así que una serie de 14 a 19 meses se quedaba sin datos de entrenamiento; el LSTM exige 18 meses y tampoco podía entrar. Ahora 14–19 meses omiten el holdout y usan la serie completa (`completado con respaldo`), menos de 14 meses devuelve `omitido` sin sobrescribir artefactos, y el LSTM solo entrena con 18 meses o más.
2. **«Escalar» y «Marcar como revisada/legítima» parecían no funcionar.** El backend sí devolvía 200 y escribía `ml_revision_anomalia`, pero `aplicar_revision()` descartaba esa respuesta y llamaba a `cargar()`, que hacía `zona.clear()` y reconstruía la tabla y los botones. La fila volvía a su estado inicial. Ahora el botón muestra su indicador, se confirma con una nota opcional, la fila se actualiza con quién y cuándo según la respuesta real, y no hay recarga ni navegación.
3. **El reentrenamiento mostraba «No se pudo iniciar».** Había dos fallos encadenados: `iniciar()` esperaba una escritura en Neon antes de responder (el cliente HTTP expiraba a los 10 s) y, después del `await`, NiceGUI creaba el `ui.timer` fuera del `slot` de la página (`RuntimeError: The current slot cannot be determined…`). El POST ya no espera a la base; el bloqueo entre procesos se comprueba en segundo plano; las actualizaciones de UI se hacen dentro de `with cliente_ui:`; el POST usa un timeout propio de 30 s.
4. **Popup «Message too long».** Viene del JavaScript estático de NiceGUI: `too_long_message_popup` está siempre en el DOM y se muestra solo si un mensaje client→server supera `MAX_WEBSOCKET_MESSAGE_SIZE = 1000000 - 100`. En estas páginas `aria-hidden="true"`, la consola no tenía errores y la red devolvió 200 en todos los recursos; no era un fallo de las pantallas ML.
5. **Origen de recomendaciones ilegible.** El autoencoder devolvía `fuente: "autoencoder"` y la tarjeta lo mostraba como `AUTOENCODER`. El servicio normaliza el origen a `sector`, `global` u `historial propio` y la razón a español; la interfaz mantiene un catálogo cerrado como respaldo. Las empresas nuevas de sector muestran `ORIGEN: SECTOR`.

## Cambios principales

- `ml_jobs` con estados `pendiente`, `en curso`, `completado`, `completado con respaldo`, `completado con avisos`, `omitido` y `error`; migración aditiva `20261128_0010` ya aplicada. Progreso por etapas y épocas, porcentaje, transcurrido/ETA, aviso a los 5 minutos, cancelación y conservación del modelo anterior si falla.
- `GET /api/v1/ml/entrenamiento/{job_id}` y `POST /api/v1/ml/entrenamiento/{job_id}/cancelar`; sondeo desde `/admin/ml` con `ui.timer` de 1,5 s.
- Selectores dependientes de categoría y producto, horizonte 3/6/12, y texto «Aún no hay suficientes datos para este producto» cuando no hay serie suficiente.
- Recomendaciones sin IDs manuales: selector de empresa con buscador, opción `Empresa nueva de sector: …`, exclusiones con chips agrupados por categoría, imagen, nombre, categoría, razón y origen legible.
- Asistente con catálogo cerrado de seis intenciones, parámetros guiados, texto «Entendí tu pregunta como: …», tabla o gráfico pequeño, `cliente_id` forzado en el portal y `facturas_en_revision` bloqueado para empresas.
- Reglas reales nuevas (`serie_repetida`, `cantidad_atipica`, `pedido_fuera_de_patron`) combinadas con Isolation Forest, y siembra demo idempotente en `scripts/seed_anomalias_demo.py` con 16 anomalías y 2 controles normales.

## Siembra demo sobre Neon (salida real, segunda ejecución)

```text
Facturas demo creadas: 0 (ya existían: 18).
Sugerencias marcadas: 0.
Sin marcar: 0.
```

La primera ejecución creó 18 facturas `MLANOM-*`, marcó 16 sugerencias y dejó 2 controles sin marcar (`FAC-2026-0296`, 51.37/100; `FAC-2026-0297`, 50.58/100). La siembra no crea cuentas ni contraseñas, reutiliza los históricos `ML-HIST-*`, no mueve inventario y `--limpiar` solo borra las filas `DEMO-ANOMALIAS-ML`.

## E2E visual

| Rol | Escena | Captura |
| --- | --- | --- |
| Admin | Diálogo corto con nota opcional | [`admin-dialogo-revision.png`](evidencia_ml_mejoras/admin-dialogo-revision.png) |
| Admin | Bandeja actualizada sin recargar | [`admin-anomalias-despues.png`](evidencia_ml_mejoras/admin-anomalias-despues.png) |
| Admin | Escalada con estado contable intacto | [`admin-escalada.png`](evidencia_ml_mejoras/admin-escalada.png) |
| Admin | Marcar como legítima con nota | [`admin-legitima.png`](evidencia_ml_mejoras/admin-legitima.png) |
| Admin | Barra de progreso al inicio | [`admin-progreso-t0.png`](evidencia_ml_mejoras/admin-progreso-t0.png) |
| Admin | Barra de progreso en movimiento | [`admin-progreso-t3.png`](evidencia_ml_mejoras/admin-progreso-t3.png) |
| Admin | Progreso al 68 % con épocas y ETA | [`admin-progreso-t7.png`](evidencia_ml_mejoras/admin-progreso-t7.png) |
| Admin | Final `completado con respaldo` | [`admin-progreso-final.png`](evidencia_ml_mejoras/admin-progreso-final.png) |
| Admin | Asistente guiado | [`admin-asistente-guiado.png`](evidencia_ml_mejoras/admin-asistente-guiado.png) |
| Admin | Empresa nueva de sector y exclusión | [`admin-recomendaciones-sector.png`](evidencia_ml_mejoras/admin-recomendaciones-sector.png) |
| Empresa | Categoría → producto dependiente | [`portal-pronostico-dependiente.png`](evidencia_ml_mejoras/portal-pronostico-dependiente.png) |
| Empresa | Asistente solo con datos propios | [`portal-asistente-guiado.png`](evidencia_ml_mejoras/portal-asistente-guiado.png) |
| Empresa | Recomendaciones con origen legible | [`portal-recomendaciones-origen.png`](evidencia_ml_mejoras/portal-recomendaciones-origen.png) |

Texto leído del DOM durante el reentrenamiento real:

```text
2 %  | Etapa: anomalias: Extrayendo rasgos   | Transcurrido: 0m 03s · Estimado: 2m 27s
65 % | Etapa: recomendaciones: Autoencoder   | Transcurrido: 0m 15s · Estimado: 0m 08s
68 % | Etapa: recomendaciones: Evaluando     | Transcurrido: 0m 32s · Estimado: 0m 15s
anomalias: completado · 419 facturas
pronostico: completado con respaldo · Serie de 16 meses; sin validación temporal, serie completa; LSTM omitida por serie corta.
Estado: completado con respaldo | Reentrenamiento completado con respaldo.
```

La barra determinada pasó de `transform: scale3d(0.02, 1, 1)` a `scale3d(0.68, 1, 1)` y el trabajo terminó al 100 %. El alcance del pronóstico JWT no se rompió: `Factura.estado` sigue `emitida` en las filas revisadas; solo cambió `ml_revision_anomalia`:

```text
FAC-2026-0287 escalada           emitida  Escalado en prueba E2E.
FAC-2026-0287 revisada_legitima  emitida  Revisada en E2E; el estado contable no cambia.
```

## Pruebas

Salida real de las suites completas, con la base aislada `factura_test`:

Comando real (base aislada, sin apuntar a la base principal):

```bash
TEST_DATABASE_URL='postgresql+psycopg://factura:factura@localhost:55432/factura_test' \
  python -m pytest backend -q
```

```text
726 passed, 18 warnings in 282.09s (0:04:42)
```

```bash
python -m pytest ui/tests -q
```

```text
182 passed, 2 warnings in 60.37s (0:01:00)
```

La prueba aislada de la siembra también se ejecuta con SQLite y verifica idempotencia, evaluación real e idempotencia de `--limpiar` sin tocar Neon:

```bash
python -m pytest backend/tests/services/test_seed_anomalias_demo.py -q
```

```text
2 passed, 1 warning in 4.72s
```

Ninguna prueba escribe credenciales, ni modifica migraciones ya aplicadas.
