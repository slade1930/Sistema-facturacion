# Evidencia del rediseño de dashboards

Esta evidencia cubre `/portal/inicio`, `/admin/panel` y las pantallas de ML. Todas las capturas se tomaron contra la aplicación local con la base aislada `factura_test`. La empresa «evidencia dashboards» es una cuenta de demostración creada solo para las capturas: sus cifras están vacías a propósito y por eso se ven los estados vacíos reales, sin datos inventados.

## Antes y después

| Pantalla | Antes | Después |
| --- | --- | --- |
| Portal de empresa, escritorio, claro | `antes_portal_empresa_desktop.png` | `despues_portal_empresa_desktop.png` |
| Portal de empresa, móvil, claro | `antes_portal_empresa_movil.png` | `despues_portal_empresa_movil.png` |
| Portal de empresa, escritorio, oscuro | — (la interfaz anterior no tenía tema oscuro en el dashboard) | `despues_portal_empresa_oscuro.png` |
| Panel de administración, escritorio, claro | `antes_admin_desktop.png` | `despues_admin_desktop.png` |
| Panel de administración, móvil, claro | `antes_admin_movil.png` | `despues_admin_movil.png` |
| Panel de administración, escritorio, oscuro | — | `despues_admin_oscuro.png` |
| Panel admin, ML anomalías, escritorio, claro | — | `despues_admin_ml_anomalias.png` |
| Panel admin, ML pronóstico, escritorio, claro | — | `despues_admin_ml_pronostico.png` |
| Portal, ML pronóstico, escritorio, claro | — | `despues_portal_ml_pronostico.png` |

Los archivos se guardan en `docs/evidencia_dashboards/` y son capturas reales del navegador (sin montajes ni datos sintéticos en las gráficas). Durante la captura aparece un aviso oculto del template de NiceGUI 3.19 («Connection lost / Message too long») que no corresponde a ningún mensaje WebSocket saliente y debe ignorarse.

## Qué cambió

- **Estructura:** sidebar colapsable con Material Symbols, topbar con buscador de secciones, notificaciones reales, alternancia de tema y perfil; grilla responsive de 12 columnas.
- **Tokens:** Inter local, radios de 12–16 px, sombras suaves, escala de neutros y colores semánticos; claro y oscuro persistentes por usuario.
- **Componentes:** KPIs con variación y sparkline, tarjetas de gráfica ECharts, tablas paginadas con exportación CSV/PDF, badges de estado y estados vacíos explicativos.
- **Gráficas:** área con pronóstico y banda, barras horizontales, donas, heatmap, gauge, radar y sparklines con tooltips en español.
- **Datos:** se conservan los endpoints existentes. `evaluado: false` muestra el motivo del backend o un texto explicativo, nunca una serie falsa. Las anomalías solo sugieren: no se modifica `Factura.estado`.

## Funciones comprobadas en el navegador

- Selector `Período` del panel: al elegir «Este año» se observó el rótulo «Datos del 01/01/2026 al 29/11/2026», contra «30/10/2026 al 29/11/2026» en el estado inicial; las cifras se recalculan con los parámetros enviados al backend. El portal ofrece el selector de 3/6/12 meses del pronóstico.
- Botones `Descargar CSV` y `Descargar PDF`: las pruebas capturan los bytes descargados y comprueban BOM UTF-8, delimitador `;`, números en español y la cabecera `%PDF` respectivamente.
- Cambio de tema: al alternar, `document.body.className` pasa de `body--light` a `body--dark` y la elección se conserva al recargar.
- Bandeja de anomalías: revisar/legitimar y escalar abren un diálogo con nota opcional y registran la auditoría sin cambiar el estado contable.
- Búsqueda del topbar: filtra secciones del menú según el rol.
- Enlaces del sidebar, notificaciones y acceso al asistente: navegan a rutas reales.

## Pruebas

La salida completa de las suites queda registrada en `docs/evidencia_dashboards/salida_pruebas.txt`.

- Interfaz: `ui/tests` (incluye `test_sistema_diseno_dashboards.py`, `test_admin_panel.py` y `test_portal_empresas.py`).
- Backend: `backend/tests`.

Ambas suites se ejecutan con `TEST_DATABASE_URL` apuntando a `factura_test`; nunca contra la base de trabajo.

## Compatibilidad

El cambio se aísla en clases `db-*` dentro del shell nuevo. No se reemplazaron `montar_layout`, `montar_admin`, `montar_portal`, formularios ni tablas compartidas, y no se agregaron dependencias.
