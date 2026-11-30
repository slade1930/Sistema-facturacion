# Sistema de Facturación (FastAPI + NiceGUI)

Aplicación web de facturación para Panamá con generación de facturas PDF, historial, duplicación y anulación, códigos QR de verificación y gestión de catálogo y pedidos B2B.

Versión en FastAPI de [Factura](https://github.com/moisesroyal/Factura).

## Levantar el proyecto

Lo único que necesitás instalado es Docker con Docker Compose. Las dependencias de Python van dentro del contenedor, así que no hace falta crear un virtualenv.

```bash
git clone https://github.com/slade1930/Sistema-facturacion.git
cd Sistema-facturacion
git checkout desarrollo
git pull
cp .env.example .env.local
# Pedí los valores reales al líder por un canal privado y completá .env.local
docker compose --env-file .env.local up --build
```

La primera vez `--build` arma la imagen. Después podés usar `docker compose --env-file .env.local up -d` para dejarlo corriendo en segundo plano.

`.env.local` está en `.gitignore`: nunca se sube al repositorio. Contiene la URL de Neon y las credenciales de Cloudinary, además de `API_KEY` y `FACTURA_HMAC_KEY`, que son obligatorias. Los valores de ejemplo de `.env.example` son falsos.

Para más detalle, mirá [variables de entorno](docs/despliegue/variables-de-entorno.md) y [instalación](docs/despliegue/instalacion.md).

## Probar que levantó

- **http://localhost:8000/health** → debe devolver `{"status":"ok"}`
- **http://localhost:8000/docs** → documentación de FastAPI, con `/health` para probar desde el navegador

```bash
curl http://localhost:8000/health
```

Si algo falla, revisá [errores comunes](docs/despliegue/errores-comunes.md).

## Base de datos y imágenes en la nube

Todos trabajamos sobre la misma base de Neon y el mismo cloud de Cloudinary. Ya no hay bases locales con claves distintas.

- **`DATABASE_URL`** es la URL pooler de Neon que usa la API. **`DATABASE_URL_UNPOOLED`** es opcional: Alembic la prefiere para migrar y, si falta, se deriva de `DATABASE_URL` quitando `-pooler`.
- Las fotos de categorías y productos se suben a **Cloudinary** con `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET`. En la base se guardan la `secure_url` y el `public_id`, no archivos locales.
- Los logos de configuración siguen guardándose en `backend/media/`; por eso Compose mantiene el volumen `ui_media`.
- El servicio local `db` de Postgres quedó como opción con perfil: `docker compose --profile local-db up db`. No hace falta para trabajar.

### Para cada integrante

```bash
git pull
cp .env.example .env.local   # si todavía no lo tenés
# Pedí los valores reales al líder por un canal privado, nunca por el repo
cd backend && alembic upgrade head && cd ..
python scripts/seed_categorias.py
docker compose --env-file .env.local up --build
```

El seed es idempotente: si se corre dos veces, omite lo que ya existe y no duplica categorías ni productos. El equipo de catálogo puede seguir añadiendo datos con el admin y todos los ven al instante porque apuntamos a la misma base.

## Crear el administrador

1. Definí tus propios valores en `.env.local`. Para la creación podés exportar `ADMIN_PASSWORD` en tu terminal; si no la definís, la CLI te la pedirá de forma interactiva. No escribas ese valor en un archivo versionado ni lo pases como argumento.
2. Con los contenedores levantados, ejecutá:

   ```bash
   docker compose exec backend python -m app.cli.crear_admin --usuario nombre-elegido
   ```

3. Entrá a `http://localhost:8080/login`, iniciá sesión con ese usuario y completá el cambio de clave que se pide en el primer acceso.

## Registrar una empresa de prueba

1. Abrí `http://localhost:8080/registro`.
2. Completá nombre de la empresa, RUC, correo, dirección, teléfono, sucursal, sector (`tecnologia`, `turismo`, `supermercado`, `alimentos`, `construccion`, `salud`, `educacion`, `comercio` u `otros`) y una contraseña de tu elección que cumpla la política: entre 8 y 64 caracteres, con al menos una mayúscula y un número. No hay valores por defecto.
3. Al guardar se inicia sesión y se abre `/portal/inicio`. En `/portal/catalogo` solo aparecen productos de tu sector.
4. Agregá productos al carrito y confirmá la compra. El pedido y la factura se crean juntos; la factura aparece en `/portal/facturas` con detalle y descarga de PDF.

## Recomendaciones de arranque en frío

Una empresa recién registrada no tiene historial propio, pero el portal igual le muestra productos útiles. El panel `/portal/inicio` usa `GET /api/v1/empresas/{id}/recomendaciones` con el token de la sesión: una empresa solo puede consultar la suya; un administrador puede revisar cualquiera.

- **Privacidad:** solo se cuentan empresas distintas por producto. Nunca se devuelve qué empresa pidió qué ni se mezclan datos identificables.
- **Umbral:** un producto entra al ranking cuando lo pidieron al menos `MIN_EMPRESAS` empresas distintas (3 por defecto) en los últimos `VENTANA_DIAS` días. Los pedidos antiguos pesan menos con una semivida de `DECAIMIENTO_DIAS` días.
- **Respaldo:** si el sector no tiene suficiente historial, se usa el ranking global; si tampoco hay, se muestran novedades del catálogo. Solo aparecen productos activos con existencias.
- **Mezcla gradual:** con pedidos propios, el peso del historial crece como `pedidos / (pedidos + K)` y se combina con el ranking del sector sin reemplazar al ML actual.
- **Razones legibles:** cada tarjeta indica si viene del sector, del historial propio o de la plataforma, y se puede añadir al pedido desde la misma tarjeta.

Los parámetros `MIN_EMPRESAS`, `K`, `DECAIMIENTO_DIAS` y `VENTANA_DIAS` se ajustan en `.env.local`; mirá [variables de entorno](docs/despliegue/variables-de-entorno.md).

### Datos demo

Para probar el arranque en frío sin inventar secretos ni tocar datos reales:

```bash
cd backend
python -m app.cli.seed_demo_recomendaciones --simular   # solo muestra el plan
python -m app.cli.seed_demo_recomendaciones             # siembra en la base compartida
```

La siembra crea empresas y pedidos marcados con RUC `DEMO-FRIO-*` y notas de demostración. Es idempotente: repetirla no duplica nada. Si un sector no tiene al menos dos productos activos con stock, se omite y se informa. Los ejemplos reales contra Neon están en [evidencia de arranque en frío](docs/evidencia_arranque_frio.md).

El administrador puede corregir el sector de una empresa desde `/admin/empresas` o con `PUT /api/v1/admin/empresas/{id}/sector`; esto también permite arreglar las empresas que quedaron en `otros` cuando no tenían rubro cargado.

## Pantallas de ML y cómo leerlas

El portal de empresas agregó `✦ Recomendaciones`, `↗ Pronóstico` y `◇ Asistente` al menú de análisis, junto a `/portal/inicio`. El panel del administrador agregó `ML` con resumen, anomalías, pronóstico, recomendaciones y asistente en `/admin/ml*`.

Todas las pantallas muestran cuatro estados: cargando, con datos, vacío con una acción concreta y no disponible. Cuando el backend responde `evaluado: false`, el texto es «Aún no hay suficientes datos para esta predicción»; si el artefacto no existe, dice «Modelo no entrenado». Nunca se inventan cifras ni se muestra `None` o `NaN`. Debajo de cada resultado aparece un rótulo discreto con la fuente del modelo y la fecha del último entrenamiento. Las sugerencias automáticas también están rotuladas como tales.

- **Anomalías (admin):** es una sugerencia de revisión, no un cambio contable. El puntaje y el motivo vienen del modelo; «Marcar como revisada/legítima» y «Escalar» abren un diálogo corto con nota opcional y solo escriben `ml_revision_anomalia` con quién, cuándo y esa nota. La fila se actualiza sin recargar ni salir de la bandeja. `Factura.estado` no se toca. La bandeja se pagina y se puede exportar a CSV o PDF.
- **Pronóstico:** estima periodos futuros a partir del historial real. El portal elige categoría y producto de forma dependiente, solo entre lo que esa empresa ha pedido, y ofrece horizonte de 3, 6 o 12 meses; si no hay serie suficiente dice «Aún no hay suficientes datos para este producto». En el panel admin puede filtrar por producto. Los valores se recortan a cero: nunca aparece un mes negativo. Se cachea tres minutos.
- **Recomendaciones:** prioriza productos activos con existencias. El admin elige empresa con buscador o «Empresa nueva de sector: …», excluye productos con chips agrupados por categoría y pulsa «Ver recomendaciones». El portal usa `/api/v1/portal/ml/recomendaciones` y no mezcla datos identificables de otras empresas. Cada tarjeta trae imagen, nombre, categoría, razón en español y origen `Sector`, `Global` u `Historial propio`.
- **Asistente:** responde un catálogo cerrado de seis intenciones con selectores de mes, año, categoría, producto y empresa; muestra «Entendí tu pregunta como: …» y una tabla o gráfico pequeño. En el portal la intención `facturas_en_revision` está bloqueada y `cliente_id` se fuerza al de la sesión, así que los totales coinciden con los de la base para esa empresa. El texto libre solo existe en «Avanzado» y tampoco genera SQL. El admin ve el total global.

La privacidad se valida en el backend: una empresa solo recibe sus propios datos y un administrador ve los globales. Las respuestas del portal no exponen puntajes de anomalías ni información de otras empresas.

Capturas reales de ambos roles y el resultado de las pruebas están en [evidencia de las pantallas de ML](docs/evidencia_pantallas_ml.md). Las correcciones de esta rama, sus causas raíz, la siembra de anomalías y las capturas con acciones funcionando están en [evidencia de mejoras de ML](docs/evidencia_ml_mejoras.md).

### Mejoras sobre `feature/pantallas-ml` (issue #98)

- La serie corta ya no termina en error: con 14–19 meses se entrena sin holdout (`completado con respaldo`), con menos de 14 se omite sin sobrescribir el modelo y el LSTM solo entra desde 18 meses.
- La bandeja de anomalías ya no pierde la respuesta al revisar: el botón muestra su indicador, la fila se actualiza con quién y cuándo y el estado contable sigue intacto.
- El reentrenamiento tiene progreso real por etapas y épocas, porcentaje, transcurrido/ETA, aviso a los 5 minutos, cancelación y conservación del modelo anterior si falla. El trabajo se consulta en `GET /api/v1/ml/entrenamiento/{job_id}` y se cancela en `POST /api/v1/ml/entrenamiento/{job_id}/cancelar`.
- La siembra demo `scripts/seed_anomalias_demo.py` es idempotente, usa evaluación real (Isolation Forest + reglas), marca 16 anomalías y deja 2 controles normales; `--limpiar` borra solo esa demo.

## Sistema de diseño de los dashboards

`/portal/inicio`, `/admin/panel` y las pantallas de ML comparten un sistema visual propio, aislado del resto de la interfaz con clases `db-*`:

- **Tokens y tema:** `ui/theme.py` centraliza colores, radios, sombras y espaciado; `ui/static/dashboard/theme.css` los aplica. Se usa Inter alojada en `ui/static/fonts/` y se respeta `configuracion_negocio.color_principal` cuando la API responde.
- **Componentes:** KPIs con variación y sparkline, tarjetas de gráfica ECharts, tablas paginadas con exportación CSV/PDF, badges de estado, estados vacíos, skeletons y encabezado con breadcrumbs en `ui/components/dashboard/`.
- **Layout:** sidebar colapsable, topbar con buscador, notificaciones, cambio de tema y perfil; grilla de 12 columnas que se adapta a móvil, tablet y escritorio.
- **Datos:** solo cifras reales de los endpoints existentes. Si el modelo no está evaluado o no hay filas, se muestra una explicación en español; nunca se genera una serie falsa. Los números usan formato local (`$ 1.234,50`, `29/11/2026`).
- **Pruebas:** `ui/tests/test_sistema_diseno_dashboards.py` cubre los menús por rol, los estados vacíos, `evaluado: false` y la coincidencia de cifras con la base aislada `factura_test`.

La guía completa, con el inventario de componentes y las reglas para extenderlo, está en [Sistema de diseño de los dashboards](docs/sistema-diseno-dashboards.md). Las capturas antes/después y la salida de las pruebas están en [Evidencia de los dashboards](docs/evidencia_dashboards.md).

## Reentrenamiento y despliegue

Los artefactos viven en `backend/ml_models/` y están fuera de Git. Si faltan, la interfaz sigue funcionando y muestra «modelo no entrenado». `backend/ml_models/metadatos_entrenamientos.json` guarda fuente, fecha y métricas del último entrenamiento; el rótulo `ⓘ` de cada pantalla lee ese archivo.

Para entrenar desde la base configurada sin meter secretos en el repo:

```bash
cd backend
python ../scripts/ejecutar_con_entorno.py -- \
  python ../scripts/entrenar_ml.py --modelos anomalias,pronostico,recomendaciones,asistente
```

Sin `--modelos` entrena los cuatro. El script solo llama a las funciones de entrenamiento que ya existen, no reescribe los modelos ni cambia estados contables. En producción, después de desplegar, corré `alembic upgrade head` y el script anterior antes de abrir el panel. El administrador también puede iniciar un reentrenamiento desde `/admin/ml`: se pide confirmación, el trabajo va en segundo plano y la interfaz sondea `GET /api/v1/ml/entrenamiento/{job_id}` cada 1,5 s. Los estados son `pendiente`, `en curso`, `completado`, `completado con respaldo`, `completado con avisos`, `omitido` y `error`; si falla, se conserva el artefacto anterior.

## Base de datos de pruebas

El repositorio incluye `backend/tests/fixtures/usuarios_prueba.sql` con una cuenta de administrador y una de empresa, listas para probar altas de categorías, productos y compras. Trae solo los hashes: las contraseñas no se versionan y se comparten por el equipo.

Con los contenedores levantados y después de correr las migraciones, cargala así:

```bash
docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < backend/tests/fixtures/usuarios_prueba.sql
```

El script se puede repetir: no duplica filas y deja los contadores de IDs en su lugar. Si levantás la app con un volumen nuevo (`docker compose down -v`), volvé a cargarlo para recuperar las dos cuentas.

## Comandos útiles

```bash
docker compose ps                  # ver el estado de los contenedores
docker compose logs -f backend     # logs de la API (Ctrl+C para salir)
docker compose logs db             # logs de PostgreSQL
docker compose down                # parar todo, conservando los datos
docker compose down -v             # parar y borrar el volumen de la base (¡cuidado!)
```

Si el puerto 8000 está ocupado, cambiá en `docker-compose.yml` el mapeo `"8000:8000"` por `"8001:8000"`.

## Migraciones

`backend/alembic/versions/` contiene desde `0001` hasta `0010`. La `0003` agrega `en_revision`, `puntaje_anomalia` y `motivo_anomalia` en `factura`; la `0010` crea `ml_jobs` para el seguimiento de reentrenamientos, sin tocar columnas existentes. El servicio `backend` corre `alembic upgrade head` antes de arrancar uvicorn, así que cuando la API responde la base ya está al día.

Para una migración nueva:

```bash
docker compose exec backend alembic revision --autogenerate -m "nombre"
docker compose exec backend alembic upgrade head
```

Solo el Equipo 1 crea migraciones; los módulos de ML las piden. Ver [base de datos](docs/tecnica/base-de-datos.md).

## Pruebas

```bash
cd backend
# Si aparecen bloqueos de .pyd:
#   Windows PowerShell: $env:SQLALCHEMY_NO_CEXTENSIONS='1'
#   Linux/macOS:        export SQLALCHEMY_NO_CEXTENSIONS=1
python -m pytest tests -q
```

El test de conexión se omite si no definís `DATABASE_URL`. Guía completa en [pruebas](docs/despliegue/prueba.md).

Las pruebas que tocan la base están aisladas: nunca apuntan a la base de trabajo. Primero creá la base dedicada y después pasá `TEST_DATABASE_URL`:

```bash
./scripts/preparar_db_pruebas.sh
export TEST_DATABASE_URL='postgresql+psycopg://factura:factura@localhost:55432/factura_test'
cd backend && python -m pytest -q
cd ../ui && python -m pytest tests -q
```

El guardián de `backend/tests/conftest.py` bloquea la ejecución si `TEST_DATABASE_URL` falta o apunta a la base principal. Las pantallas nuevas también tienen pruebas de roles, estados vacíos, auditoría de anomalías, reentrenamiento sin cambios contables y totales del asistente, además de selectores dependientes, exclusiones, intenciones guiadas por rol, progreso monotónico hasta 100 %, serie corta sin error y fallo real que conserva el modelo anterior.

## Cómo trabajar

Cada equipo trabaja en su rama y trae lo nuevo con `git merge desarrollo`. Prohibido subir directo a `main` o a `desarrollo` sin Pull Request con revisión de un líder de otro equipo. Las versiones de `backend/requirements.txt` las cambian solo los líderes. El `router.py` lo edita solo Moisés (Equipo 4).

## Tecnologías

- Backend: Python, FastAPI, SQLAlchemy, Alembic.
- Interfaz: NiceGUI en `ui/` (42 rutas, cliente `httpx` server-side y 182 pruebas de UI). Swagger UI de FastAPI sigue disponible en `/docs`.
- Base de datos: PostgreSQL en Neon (una sola base compartida).
- Imágenes de catálogo: Cloudinary.
- Infraestructura: Docker, Docker Compose.
- Pruebas: pytest.
- PDF: Reportlab.

## Documentación

- [Arquitectura del sistema](docs/tecnica/arquitectura.md)
- [Base de datos y esquema](docs/tecnica/base-de-datos.md) — diagrama: `docs/tecnica/esquema_facturacion_estilo_final.drawio`
- [Reglas de negocio](docs/tecnica/reglas-de-negocio.md)
- [Estructura del proyecto y ramas](docs/tecnica/estructura-proyecto.md)
- [Tecnologías y versiones](docs/tecnica/tecnologias.md)
- [Instalación](docs/despliegue/instalacion.md) y [Docker](docs/despliegue/docker.md)
- [Variables de entorno](docs/despliegue/variables-de-entorno.md)
- [Guía para ejecutar las pruebas](docs/despliegue/prueba.md)
- [Evidencia de arranque en frío contra Neon](docs/evidencia_arranque_frio.md)
- [Evidencia de las pantallas de ML](docs/evidencia_pantallas_ml.md)
- [Sistema de diseño de los dashboards](docs/sistema-diseno-dashboards.md) y [evidencia de los dashboards](docs/evidencia_dashboards.md)
- [Errores comunes](docs/despliegue/errores-comunes.md)
- [Manual de usuario](docs/manual/manual-de-usuario.md)
