# Sistema de diseño de los dashboards

Guía de uso del sistema visual aplicado a `/portal/inicio`, a todas las pantallas
de administración y a las de aprendizaje automático. El objetivo es que empresa y
administración compartan la misma lectura de datos sin reemplazar el sistema
ACETATO del resto de la aplicación.

## Principios

1. **Lo nuevo se aísla.** Las clases `db-*` viven solo dentro de `.db-shell`.
   `montar_layout`, `montar_admin`, `montar_portal`, formularios y tablas antiguas
   siguen intactos.
2. **Datos reales.** Ninguna cifra se inventa. Si el backend responde
   `evaluado: false` o no entrega filas, se muestra un estado vacío con una
   explicación. Los datos de demostración solo se usan en las capturas de
   evidencia y están rotulados como tales.
3. **El color no habla solo.** Cada estado lleva icono y texto. El foco de teclado
   es visible y las gráficas usan tooltips con números y fechas en español.
4. **Sin dependencias nuevas.** Se usan NiceGUI 3.19 (Quasar, ECharts, tablas),
   CSS propio y Inter alojada en `ui/static/fonts/`.

## Tokens

`ui/theme.py` define la fuente única de verdad:

| Grupo | Tokens | Uso |
| --- | --- | --- |
| Color | `--db-primary`, `--db-primary-strong`, `--db-primary-soft`, `--db-success`, `--db-warning`, `--db-error`, `--db-info` | acentos, badges y gráficas |
| Neutros | `--db-neutral-50 … 950` | superficies, bordes y texto |
| Espaciado | `--db-space-xs … 2xl` (4 a 32 px) | separación coherente |
| Radio | `--db-radius-sm/md/lg/pill` (8/12/16/999 px) | tarjetas, botones y badges |
| Sombra | `--db-shadow-card`, `--db-shadow-float` | elevación suave |
| Tipografía | Inter, 14 px cuerpo, 24 px título, 32 px KPI | `ui/static/fonts/` con licencia OFL |

`color_principal()` lee `GET /api/v1/configuracion`, valida `#RRGGBB` y memoriza
el resultado con `lru_cache`. Si la API no responde, usa `#6D5EF8`. El color del
negocio se aplica al tema nuevo; la paleta global de Quasar no se modifica.

`inyectar_tema()` se llama una sola vez desde `ui/app.py` y añade el CSS con
`ui.add_head_html(..., shared=True)`.

## Componentes

Todos viven en `ui/components/dashboard/` y se exportan desde su `__init__.py`:

| Componente | Archivo | Qué resuelve |
| --- | --- | --- |
| `kpi()` | `kpis.py` | número grande, variación con flecha, pie de texto y sparkline |
| `tarjeta()` | `estados.py` | contenedor de 12 columnas con encabezado, acciones y hover |
| `encabezado()` | `estados.py` | título, subtítulo, breadcrumbs y botones de acción |
| `badge_estado()`, `badge_texto()` | `estados.py` | estado con icono y texto, nunca solo color |
| `estado_vacio_dashboard()` | `estados.py` | explicación cuando no hay datos o el modelo no está evaluado |
| `esqueleto_dashboard()` | `estados.py` | carga diferida con bloques animados |
| `barra_progreso()`, `sello_evaluado()`, `tabla_resumen()` | `estados.py` | progreso, estado de ML y pares etiqueta/valor |
| `tabla_dashboard()`, `columna()`, `botones_exportar()` | `tablas.py` | tabla paginada/ordenable y exportación CSV/PDF real |
| `formatos` | `formatos.py` | `1.234,50`, `$ 1.234,50`, `29/11/2026`, CSV con `;` y BOM, PDF con Reportlab |
| gráficas | `graficos.py` | `area_pronostico`, `barras`, `horizontales`, `donas`, `gauge`, `heatmap`, `radar`, `sparkline` |
| `dashboard()` | `layout.py` | sidebar colapsable, buscador, notificaciones, tema y perfil |
| `construir_shell()` | `layout.py` | construye el shell y deja abierto el slot de contenido |
| `dashboard_admin()` | `admin.py` | coloca las pantallas ACETATO de admin dentro del mismo shell |

El archivo `graficos.py` conserva `grafico()` para las pantallas que todavía usan
el portal anterior.

## Layout

`dashboard(titulo, ruta_activa=..., subtitulo=..., migas=..., avisos=..., acciones=..., rol=...)`
es un contextmanager: todo lo que se cree dentro se coloca en el contenido.

- Sidebar fija de 248 px que se colapsa a 76 px. El estado se guarda en
  `app.storage.user["db_sidebar"]`.
- Topbar con buscador que filtra secciones reales del menú, notificaciones
  calculadas al abrir, cambio de tema y menú de perfil.
- El modo oscuro se guarda en `app.storage.user["db_modo_oscuro"]`. Al cambiar se
  recarga la página para que ECharts vuelva a aplicar el tema.
- Contenido a ancho completo dentro de `.db-contenido`; se anula el límite de
  1180 px que ACETATO aplicaba a `.nicegui-content`. Las tarjetas usan grilla de
  12 columnas. A 1024 px pasan a 6 columnas; a 768 px el sidebar se vuelve un
  panel deslizante y todas las tarjetas ocupan el ancho completo.
- `body:has(.db-shell)` aísla estos ajustes: las pantallas que no usan el shell
  nuevo conservan el layout ACETATO original.

## Administración

Las pantallas bajo `/admin` y las compartidas (`/facturacion/nueva`,
`/configuracion`, `/pedidos/...`) llaman a `dashboard_admin()` en lugar de
`montar_admin()`/`montar_layout()`. El helper inyecta los recursos ACETATO,
abre el shell con `rol="admin"` y deja el contenido posterior dentro de `<main>`;
no reemplaza los componentes ni los generadores compartidos.

Los componentes `orq-*` que aparecen dentro de `.db-shell` se alinean con los
tokens del dashboard (superficies, radios, sombras, tipografía y contraste claro/
oscuro). Como ACETATO y Quasar declaran reglas `!important` en capas posteriores,
los ajustes del shell se declaran en `@layer theme`, que se registra primero y
por eso gana en la cascada sin afectar al resto de la aplicación.

## Gráficas

Todas usan `ui.echart` con `tema_echarts(oscuro=...)`. Los tooltips se definen con
la propiedad dinámica `:formatter` de NiceGUI y `Intl.NumberFormat('es-ES')`.
Las series llevan animación `cubicOut`, degradados del color principal, barras
redondeadas y leyendas compactas. `area_pronostico` superpone la proyección del
modelo y una banda suave sobre la serie real cuando `evaluado` es verdadero.

## Datos y rendimiento

- Los KPIs y las tablas se calculan sobre las respuestas de los endpoints reales
  que ya consumía cada pantalla. No se agregaron endpoints nuevos.
- Las consultas pesadas se lanzan con `asyncio.gather` + `asyncio.to_thread` y las
  plantillas de ML tienen caché del lado del backend (180 s). El panel no
  reentrena modelos: solo consulta el estado del job cuando el usuario lo pide.
- Las tablas se paginan (5 o 10 filas) y las listas largas se limitan antes de
  dibujarse.
- `evaluado: false` muestra el motivo devuelto por el backend o un texto
  explicativo. Nunca se genera una serie falsa para rellenar la gráfica.

## Cómo extenderlo

1. Traer datos del endpoint real y normalizarlos a una lista de diccionarios.
2. Abrir `with dashboard(...)` y crear zonas con `ui.element("div")` para poder
   limpiarlas y redibujarlas sin reconstruir la página.
3. Usar `tarjeta(columna=…)` y componentes `db-*`. No copiar estilos en línea.
4. Formatear cada número con `formatos` antes de mostrarlo.
5. Añadir una prueba en `ui/tests/test_sistema_diseno_dashboards.py` o en la
   prueba de la pantalla correspondiente.

## Evidencia

Las capturas antes/después, la salida real de pytest y el detalle por pantalla se
documentan en `docs/evidencia_dashboards.md`.
