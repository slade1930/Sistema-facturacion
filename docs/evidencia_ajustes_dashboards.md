# Evidencia de los ajustes finales de los dashboards

Esta ronda amplía la entrega de PR #104 con historial y verificación rediseñados,
formularios más claros, acciones reales por fila, anomalías en tiempo real y un
asistente guiado renovado. Todos los datos mostrados en las capturas vienen de
la instancia local; no hay gráficas ni cifras inventadas.

## Capturas

Las capturas nuevas están en `docs/evidencia_dashboards/`:

- `despues_historial_redisenado.png` y `despues_historial_redisenado_movil.png`.
- `despues_verificar_redisenado.png`.
- `despues_catalogo_acciones.png` y `despues_catalogo_acciones_movil.png`.
- `despues_pedidos_acciones.png` y `despues_pedidos_acciones_movil.png`.
- `despues_empresas_acciones.png`.
- `despues_anomalias_tiempo_real.png`.
- `despues_asistente_renovado.png` y `despues_asistente_renovado_movil.png`.

## Comprobación en navegador

Se revisaron las rutas `/admin/panel`, `/facturacion/historial`, `/verificar`,
`/admin/catalogo`, `/admin/catalogo/categorias`, `/admin/pedidos`,
`/admin/empresas`, `/admin/ml/anomalias` y `/admin/ml/asistente`.

- El shell `db-*` aparece en las rutas administrativas y también en historial y
  verificación, que mantienen la cabecera compartida.
- Al elegir la primera fila de productos, categorías, pedidos y empresas, la
  barra de acciones cambia a «Producto seleccionado», «Categoría seleccionada»,
  «Pedido seleccionado» y «Empresa seleccionada», y los tres botones quedan
  habilitados.
- El asistente administra nueve opciones guiadas. Sus tres entradas de texto
  son selectores de solo lectura; no hay cajas de texto libre.
- La página de anomalías muestra «Ver anomalía», «Marcar como revisada/legítima»
  y «Escalar» sobre datos reales del backend.
- Con ancho de 375 px y 768 px, `document.documentElement.scrollWidth` coincide
  con `window.innerWidth` en todas las rutas revisadas: no hay desbordamiento
  horizontal.
- El cambio de claro a oscuro modifica el fondo del shell de
  `rgb(248, 250, 252)` a `rgb(2, 6, 23)` y no produjo errores de consola.
- La consola del navegador no registró errores. El aviso «Connection lost /
  Message too long» pertenece a la plantilla de NiceGUI 3.19 y está documentado
  en `docs/evidencia_dashboards.md`; no corresponde a un mensaje WebSocket real.

## Pruebas

Comando de UI:

```bash
PYTHONPATH="/home/sladezz/factura-fastapi:/home/sladezz/factura-fastapi/backend:/home/sladezz/factura-fastapi/ui" \
TEST_DATABASE_URL="postgresql+psycopg://factura:factura@localhost:55432/factura_test" \
/home/sladezz/.cache/sistema-facturacion-venv/bin/python -m pytest ui/tests -q -p no:cacheprovider
```

Resultado: **200 passed, 1 warning**. Salida completa en
`docs/evidencia_dashboards/salida_pruebas_final_ui.txt`.

Comando de backend, ejecutado desde `backend/`:

```bash
TEST_DATABASE_URL="postgresql+psycopg://factura:factura@localhost:55432/factura_test" \
/home/sladezz/.cache/sistema-facturacion-venv/bin/python -m pytest -q -p no:cacheprovider
```

Resultado: **733 passed, 17 warnings**. Salida completa en
`docs/evidencia_dashboards/salida_pruebas_final_backend.txt`.

## Cambios verificados

- Historial y verificación usan `dashboard(...)` sin reemplazar los generadores
  anteriores que comparan `innerHTML` en las pruebas.
- Productos, categorías, pedidos y empresas comparten `AccionesFila`, con
  selección simple y acciones reales contra endpoints existentes o nuevos.
- Los formularios usan `db-forma`, `db-forma__seccion`, `db-forma__rejilla` y
  etiquetas Quasar corregidas para NiceGUI 3.19 (`q-field--float`).
- Las anomalías registran revisión o escalado sin tocar `Factura.estado`, y el
  KPI del panel baja de 5 a 4 mediante el total de pendientes del backend.
- El asistente mantiene las opciones y textos exigidos por las pruebas, con una
  presentación jerárquica sin cajas de texto libre.
