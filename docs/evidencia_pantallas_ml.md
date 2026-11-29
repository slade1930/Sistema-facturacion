# Evidencia de las pantallas de ML

Evidencia real de la rama `feature/pantallas-ml` contra Neon y la base aislada de pruebas. No incluye credenciales ni datos privados de personas: las capturas se hicieron con cuentas temporales de demostración creadas solo para esta verificación.

Las correcciones posteriores de `feature/ml-mejoras` (causas raíz, barra de progreso en movimiento, bandeja con acciones funcionando y siembra de anomalías) están en [evidencia de mejoras de ML](evidencia_ml_mejoras.md).

## Capturas E2E

Sesión iniciada con una empresa de tecnología y con una cuenta de administrador. Navegador headless sobre la interfaz NiceGUI levantada con `BACKEND_URL` apuntando a la API local conectada a Neon.

| Rol | Pantalla | Captura |
| --- | --- | --- |
| Empresa | `/portal/inicio` | [`portal-inicio.png`](evidencia_pantallas_ml/portal-inicio.png) |
| Empresa | `/portal/recomendaciones` | [`portal-recomendaciones.png`](evidencia_pantallas_ml/portal-recomendaciones.png) |
| Empresa | `/portal/pronostico` | [`portal-pronostico.png`](evidencia_pantallas_ml/portal-pronostico.png) |
| Empresa | `/portal/asistente` | [`portal-asistente.png`](evidencia_pantallas_ml/portal-asistente.png) |
| Administrador | `/admin/ml` | [`admin-ml.png`](evidencia_pantallas_ml/admin-ml.png) |
| Administrador | `/admin/ml/anomalias` | [`admin-ml-anomalias.png`](evidencia_pantallas_ml/admin-ml-anomalias.png) |
| Administrador | `/admin/ml/pronostico` | [`admin-ml-pronostico.png`](evidencia_pantallas_ml/admin-ml-pronostico.png) |
| Administrador | `/admin/ml/recomendaciones` | [`admin-ml-recomendaciones.png`](evidencia_pantallas_ml/admin-ml-recomendaciones.png) |
| Administrador | `/admin/ml/asistente` | [`admin-ml-asistente.png`](evidencia_pantallas_ml/admin-ml-asistente.png) |

En las capturas se ve el rótulo `ⓘ Fuente… · Último entrenamiento…` y el rótulo de sugerencia automática. El pronóstico del portal muestra el estado no disponible con el texto acordado porque esa empresa no alcanza la ventana mínima de meses; no se inventaron cifras para rellenar la pantalla.

## Verificación de la API contra Neon

Respuestas reales de los endpoints que consumen las pantallas. Se omiten tokens y claves.

```text
estado 200 {"anomalias": {"entrenado": true, "fuente": "Isolation Forest"}, "pronostico": {"entrenado": true, "fuente": "LSTM + SARIMAX/Holt-Winters"}, "recomendaciones": {"entrenado": true, "fuente": "Autoencoder PyTorch"}, "asistente": {"entrenado": true, "fuente": "Red local de intenciones"}}
portal pronostico 200 {"evaluado": false, "motivo": "datos insuficientes"}
portal recomendaciones 200 {"evaluado": true, "modelo": "recomendaciones_autoencoder", "productos": [163, 162, 161, 164, 493]}
portal asistente 200 {"evaluado": true, "intencion": "ventas_por_mes", "total": "97765.47", "n": 10}
admin anomalias 200 {"total": 9, "items": 3, "evaluado": true}
admin pronostico 200 {"evaluado": true, "periodos": ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"], "valores": [13991.82, 28989.35, 17228.78, 26709.89, 17453.92, 29519.75]}
```

El total del asistente coincide con las facturas de la empresa de la sesión; el pronóstico global no tiene meses negativos; las recomendaciones del portal no exponen qué empresa compró cada producto.

## Pruebas

Backend, con la base aislada `factura_test` en el puerto `55432`:

```bash
TEST_DATABASE_URL='postgresql+psycopg://factura:factura@localhost:55432/factura_test' \
  python -m pytest backend -q
```

```text
713 passed, 18 warnings in 49.34s
```

Interfaz:

```bash
python -m pytest ui/tests -q
```

```text
171 passed, 2 warnings in 14.29s
```

Los avisos son de dependencias (Starlette, cacheprovider y convergencia de Statsmodels), no fallos. Las pruebas nuevas cubren roles y `403`, estados vacíos y `evaluado: false`, auditoría de anomalías, reentrenamiento sin cambios contables y totales del asistente.
