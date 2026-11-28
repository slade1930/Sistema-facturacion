# ACETATO — sistema de diseño, versión 2

Fuente de verdad de la interfaz. Toda clase, color, sombra o movimiento que aparezca en `ui/` debe explicarse acá. Si no se explica, se quita.

Esta versión reemplaza la de ORQUÍDEA. Conserva lo que es lenguaje propio —el ticket troquelado, los sellos de estado, las fuentes locales y el fucsia como foco— y cambia el soporte: de papel a **acetato teñido de orquídea**. La interfaz debe sentirse como una hoja translúcida sobre un talonario limpio, no como un panel de control genérico.

## 1. Concepto

Sistema de facturación para Panamá: talonario, sello, perforado y ahora acetato. Personalidad: limpio, translúcido, preciso, cálido.

- Blanco y morado dominan. El fucsia solo aparece donde pide atención: foco, activo, oferta, error.
- El escenario ciruela oscuro existe solo en acceso y registro. En el resto, el fondo es blanco con dos o tres siluetas grandes de pétalo en violeta a baja opacidad, fijas y estáticas.
- El vidrio necesita algo detrás: las siluetas y la hoja troquelada. Nunca un degradado morado-azul ni un resplandor decorativo.
- Cada superficie con texto es suficientemente opaca para contraste AA. El vidrio es un material, no una excusa para bajar el contraste.

### Revisión contra la plantilla

¿Esto lo haría cualquier sistema de facturación morado? No, por cinco decisiones concretas:

1. La navegación es un **talonario**: pestañas con faja deslizante y un dock inferior con la misma faja, no una barra de menú estándar.
2. La ficha de producto es una **hoja de acetato** con esquina troquelada; la oferta es una etiqueta de precio con el anterior tachado, nunca un sello rotado.
3. Las ofertas viven en una **carpeta de plástico** con lomo y hojas, no en un carrusel de tarjetas.
4. El ticket sigue troquelado y el sello sigue siendo el único golpe de tinta; no hay tarjetas idénticas con la misma sombra.
5. La paleta de comandos se llama **Índice** y busca vistas y productos; no es un buscador global con otro nombre.

Lo que se quitó deliberadamente: héroe centrado, flechas al final de los botones, emojis, MAYÚSCULAS con tracking sobre cada título, puntos medios entre metadatos, texto mono pequeño, brillos gratis y elevación de tarjetas al pasar el cursor.

## 2. Paleta y tokens

| Nombre del token | Hex | Semántica |
|---|---|---|
| `--tinta` | `#220A3A` | Texto fuerte, trazo de marca, foco de lectura |
| `--violeta` | `#6C2BD9` | Acción principal, faja activa, siluetas |
| `--violeta-hondo` | `#3A0088` | Sombras de marca y borde interior del vidrio |
| `--fucsia` | `#D4157F` | Foco, activo, oferta que pide atención, relleno de sello |
| `--fucsia-tinta` | `#A30F61` | Texto fucsia sobre lila o vidrio |
| `--lila` | `#F1EAFD` | Superficies suaves, filas alternas, esqueletos |
| `--lila-borde` | `#E4D6FA` | Divisores y borde de hoja |
| `--lila-hielo` | `#FBF8FF` | Filas pares y fondos de datos |
| `--pétalo` | `#FFFFFF` | Hoja, ticket, superficie sólida de lectura |
| `--fondo` | `#FCFAFF` | Fondo de página |
| `--ciruela` | `#1B0B2E` | Escenario de acceso y registro |
| `--éxito` | `#145C45` | Emitida, confirmación |
| `--alerta` | `#7A4A00` | En revisión, advertencia |
| `--error` | `#9C1B2E` | Fallo, acción peligrosa |
| `--anulada` | `#6B5F77` | Anulada y texto secundario |

Contraste mínimo exigido, calculado con WCAG 2.1: texto normal 4,5:1; texto grande 3:1; componentes y foco 3:1. El fucsia `#D4157F` sobre lila no llega a AA para texto: sobre lila se usa `--fucsia-tinta`. El fucsia puro queda reservado a rellenos con texto blanco y a marcas de 1–4 px.

### Superficies de vidrio

| Superficie | Composición | Uso | Opacidad mínima |
|---|---|---|---|
| `vidrio-hoja` | `--pétalo` al 96 % + borde interior `--violeta-hondo` al 10 % | Paneles con texto | 0,96 |
| `vidrio-flotante` | `--pétalo` al 92 % + `backdrop-filter: blur(12px)` | Barra superior, dock, cajón | 0,92 |
| `vidrio-decorativo` | `--lila` al 86 % | Faja del indicador, adornos sin texto | 0,86 |
| `vidrio-acceso` | `--ciruela` al 88 % sobre resplandor | Tarjeta de login y registro | 0,88 |

Máximo tres capas con `backdrop-filter` por pantalla y nunca anidadas más de dos. En `prefers-reduced-transparency: reduce` o `prefers-contrast: more`, todas pasan a superficie sólida: `--pétalo` en claro, `--ciruela` en acceso, con borde de 2 px.

### Sombras con intención

| Token | Valor | Dónde |
|---|---|---|
| `--sombra-hoja` | `0 1px 0 var(--lila-borde), 0 10px 28px rgb(34 10 58 / 0.08)` | Ticket y cajón lateral |
| `--sombra-flotante` | `0 12px 32px rgb(34 10 58 / 0.16)` | Barra y dock |
| `--sombra-sello` | `0 0 0 4px var(--pétalo), 0 10px 24px rgb(34 10 58 / 0.18)` | Sello, solo al golpear |
| `--sombra-carpeta` | `0 18px 40px rgb(34 10 58 / 0.20)` | Carpeta abierta |

No existe `box-shadow` genérica para tarjetas. Los paneles separan por borde de luz y por espacio, no por sombra.

## 3. Tipografía

- **Bricolage Grotesque** variable 400–800: títulos, folios, totales y KPI.
- **Onest** variable 400–700: texto, etiquetas, datos y tablas.
- Archivos `woff2` locales en `ui/static/fonts/` con licencia OFL. Sin CDN ni peticiones externas.
- Cifras siempre `font-variant-numeric: tabular-nums` en folios, importes, KPI y celdas numéricas.

| Nombre | Tamaño / interlineado | Uso |
|---|---|---|
| `micro` | 12 / 16 | SKU, ayuda breve, leyenda de eje |
| `dato` | 14 / 20 | Tablas, chips, metadatos |
| `cuerpo` | 16 / 24 | Texto y campos |
| `sección` | 20 / 28 | Encabezado de bloque |
| `página` | 32 / 38 | Único H1 |
| `kpi` | 44 / 48 | Cifra principal del tablero |
| `folio` | 56 / 58 | Ticket y comprobante |

Nada por debajo de 12 px. Los textos de 12–14 px nunca son la única vía de una acción.

## 4. Espaciado y radios

Escala: `4, 8, 12, 16, 24, 32, 48, 64`. Ancho útil: `1180 px`. Barra flotante: altura `64 px`, separada `16 px` del borde.

Radios con jerarquía:

| Token | Valor | Elemento |
|---|---|---|
| `--radio-hoja` | `2 px` | Ticket, comprobante, esquina troquelada |
| `--radio-control` | `10 px` | Campos y botones |
| `--radio-panel` | `18 px` | Paneles de vidrio y ficha de producto |
| `--radio-pildora` | `999 px` | Barra, dock, faja, chips, botón Índice |
| `--radio-sello` | `50 %` | Sello de estado |

Botones, enlaces, chips y campos: `44 px` mínimo de área táctil. `:focus-visible` con contorno de 2 px en `--fucsia` y separación de 2 px; en acceso, contorno en `--pétalo`.

## 5. Navegación

### Escritorio

La barra flotante es una píldora de vidrio con tres zonas: marca, pestañas y acciones. El nombre de la empresa aparece solo dentro del menú de usuario, nunca repetido en la barra. El botón **Índice** abre con `Ctrl+K` y busca vistas y productos; solo navega.

Empresa: Inicio, Catálogo, Carrito (con contador), Pedidos, Facturas, Mi cuenta.
Admin: Operación, Catálogo e inventario, Empresas, Auditoría. Los permisos no cambian.

```
┌───────────────────────────────────────────────────────────────────────┐
│  ◇ ACETATO    Inicio  Catálogo  Carrito ③  Pedidos  Facturas   [Índice]│
└───────────────────────────────────────────────────────────────────────┘
        ▲ faja de acetato deslizante, 2 px de borde de luz
```

Entre 900 y 1100 px, Pedidos, Facturas y Mi cuenta pasan a **Más**. Desde 1100 px la barra cabe en una sola fila.

### Móvil (≤900 px)

Sin hamburguesa. Dock inferior de cinco opciones con faja deslizante, `safe-area-inset-bottom` y contenido con padding inferior para no quedar tapado.

```
│  contacto                                                             │
│                                                                       │
├───────────────────────────────────────────────────────────────────────┤
│  Inicio     Catálogo    Carrito ③    Pedidos     Más                  │
│              ▔▔▔▔▔▔ faja activa                                       │
└───────────────────────────────────────────────────────────────────────┘
```

La faja es la misma idea que la pestaña de escritorio: una tira translúcida que se desliza, no un punto indicador genérico.

### Regla de textos

Un solo lugar dice dónde estás: el H1 de la página. El menú nombra secciones cortas; no repite el título. Las migas aparecen solo en detalle o flujo de segundo nivel y muestran únicamente el padre. El nombre de la empresa aparece en el menú de usuario y en el saludo del tablero, nunca dos veces en la misma fila.

Prohibido en texto visible: `NiceGUI`, `httpx`, `backend`, `API`, URLs internas, rutas de archivo, códigos técnicos, voseo. Trato de tú. Los errores se explican en español con qué pasó y cómo seguir.

## 6. Componentes

| Componente | Regla |
|---|---|
| `shell` | Una sola construcción por rol. Monta barra, dock, H1 y, solo si procede, el CSS de admin. |
| `encabezado_pagina` | Un H1 por pantalla. Título descriptivo; acción principal opcional a la derecha. |
| `panel_vidrio` | Borde de luz interior, radio `--radio-panel`, sin sombra de tarjeta. |
| `kpi` | Cifra Bricolage, etiqueta Onest, cuenta una sola vez por vista. |
| `segmentado` | Control de periodo o presentación. Faja deslizante; no botones sueltos. |
| `grafico` | `ui.echart` o SVG propio con la paleta de tokens; tooltip al pasar el cursor, sin colores nuevos. |
| `ticket_documento` | Única implementación para las siete pantallas que hoy lo repiten. Troquel superior, sello y total tabular. |
| `sello_estado` | Tinta con rotación leve; anulada tachada y gris. No es pastilla redonda. |
| `ficha_producto` | Hoja de acetato con esquina troquelada. Foto del producto cuando viene en `media/...` o http(s), marca, nombre, presentación, SKU discreto, precio y existencia solo si viene del endpoint. |
| `precio_oferta` | Precio anterior tachado, precio nuevo y etiqueta `−15 %` como precio. Nunca sello rotado. |
| `carpeta_ofertas` | Plástico esmerilado, lomo visible, tapa que gira y hojas que salen. Escape la cierra. |
| `tabla_datos` | Columnas con prioridad, primera fija, detalle en cajón lateral, lista apilada en móvil **con todas las acciones**. |
| `seccion_formulario` / `campo` | Rejilla 2/1, etiqueta arriba, ayuda y error debajo, foco fucsia. |
| `estado_vacio` / `esqueleto` / `confirmacion` | Estados explícitos; el vacío invita a actuar, nunca dice solo “sin datos”. |

### Esquema: tablero de mi empresa

```
┌ Saludo de la empresa · sector ──────────── [7] [30] [90]  [Hacer un pedido] ┐
│ ┌ Total comprado ┐ ┌ Pedidos ┐ ┌ Facturas ┐ ┌ Ahorro ┐                     │
│ │   B/. 1 284    │ │   12    │ │   11     │ │ B/. 96 │                     │
│ └────────────────┘ └─────────┘ └──────────┘ └────────┘                     │
│ ┌ Compras en el tiempo · 2/3 ┐ ┌ Por categoría · 1/3 ┐                    │
│ │        curva suave          │ │     anillo + leyenda │                    │
│ └─────────────────────────────┘ └──────────────────────┘                    │
│ ┌ Lo que más pides ┐ ┌ Recomendado para ti ┐ ┌ Actividad reciente ┐        │
│ │  1… 2… 3…        │ │  hoja + hoja         │ │ sello + sello      │        │
│ └──────────────────┘ └──────────────────────┘ └────────────────────┘        │
└────────────────────────────────────────────────────────────────────────────┘
```

El peso no es uniforme: KPI arriba, tendencia y composición en la fila principal, listas abajo. Si un dato no existe en los endpoints actuales, no se inventa ni se muestra.

### Esquema: ficha de producto

```
┌──────────────────────────────────────────────────┐
│ ◜ esquina troquelada                             │
│ [ foto del producto · 132 px ]                   │
│ DEMO CAMPO · Demo Despensa                       │
│ Arroz integral 1 kg                              │
│ Bolsa 1 kg · SKU SUP-...          [−15 %]        │
│ B/. 2,76   B/. 3,25 tachado                      │
│ Disponible · 60 unidades                         │
│ [ −  2  + ]  [ Añadir al carrito ]               │
└──────────────────────────────────────────────────┘
```

La foto se recorta con `object-fit: cover` y baja a 108 px en móvil. La marca y la categoría se leen, pero no compiten con el nombre. El descuento es una etiqueta de precio, no un sello. El vuelo al carrito termina en el contador de la barra.

### Esquema: carpeta de ofertas

```
        ┌───────────────────────────────────┐
        │  OFERTAS · Supermercado · 3       │  ← plástico esmerilado
│ lomo  │  ╱ brillo que cruza               │
        ├───────────────────────────────────┤
        │   hoja 1  ←── sale al abrir       │
        │   hoja 2                          │
        └───────────────────────────────────┘
     Enter abre · Escape cierra · reduced-motion: abierta y quieta
```

Sin ofertas, la carpeta no aparece. En móvil no hay inclinación: un toque abre.

## 7. Movimiento

Solo `transform` y `opacity`, con GSAP local. Sin bibliotecas nuevas ni CDN.

1. **Entrada por sesión:** barra, faja y H1 aparecen una vez; se guarda la marca en `sessionStorage`.
2. **Cambio de vista:** la vista saliente baja su opacidad y la entrante sube, con una capa de desenfoque estática que también desaparece por opacidad. Duración corta.
3. **KPI:** cuentan hasta su valor al entrar al tablero, una sola vez.
4. **Faja del dock y de pestañas:** se desliza con `transform`.
5. **Carrito:** el producto vuela al contador con `transform`.
6. **Sello:** golpea al emitir o verificar; es el único rebote.
7. **Carpeta:** tapa sobre el lomo y hojas deslizándose; `Escape` la cierra.
8. **Tarjeta de acceso:** inclinación 3D solo con ratón; haz de luz en el borde; destello de carga en el botón.

`prefers-reduced-motion: reduce` deja todo estático: la carpeta ya abierta, los KPI con su valor final y sin transición de vista. No hay fade+slide por sección ni hovers de elevación.

## 8. Accesibilidad

- Contraste AA calculado para cada par de tokens usado: texto sobre vidrio, fucsia, semánticos y texto sobre ciruela.
- Foco visible siempre; recorrido con `Tab` por barra, dock, Índice y carpeta.
- `Ctrl+K` abre el Índice; `Escape` lo cierra y devuelve el foco al botón.
- La carpeta abre con `Enter` y cierra con `Escape`.
- Todo componente interactivo tiene nombre accesible y estado (activo, cargando, error) que no depende solo de color.
- En `prefers-contrast: more`, superficies sólidas y bordes de 2 px. En `prefers-reduced-transparency`, vidrio sólido.

## 9. Archivos de estilo

```
ui/static/acetato/
├── tokens.css        # colores, tipografía, espacio, radios, vidrio, sombras
├── base.css          # reset, body, foco, fuentes, utilidades mínimas
├── layout.css        # barra, pestañas, dock, rejillas, cajón
├── componentes.css   # hojas, ticket, sellos, tablas, campos, KPI, carpeta
├── paginas.css       # tablero, catálogo, carrito, detalle, configuración
└── admin.css         # solo se carga cuando el rol es admin
ui/static/js/acetato.js
ui/static/vendor/gsap/
```

Se inyecta una sola vez con hash de caché. `admin.css` se carga solo para el rol admin. Cero peticiones a dominios externos en ejecución.
