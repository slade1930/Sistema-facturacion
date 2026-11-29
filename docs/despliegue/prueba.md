# Pruebas 

Explicación de cómo ejecutar las pruebas automatizadas del backend del sistema de facturación, dónde se encuentran organizadas y qué requisitos necesitan para ejecutarse correctamente.

El proyecto utiliza **pytest** para comprobar el funcionamiento de los modelos, servicios y componentes del backend.

Las pruebas se encuentran en el directorio backend/tests/ y están organizadas en carpetas según el componente que verifican.

¿Qué es pytest?
Pytest es una herramienta de Python utilizada para ejecutar pruebas automatizadas del backend. Permite comprobar que los diferentes componentes del sistema funcionan correctamente y detectar posibles errores durante el desarrollo.

En este proyecto se utiliza para ejecutar las pruebas ubicadas en backend/tests/, que verifican el comportamiento de los modelos y servicios del sistema de facturación.

## Requisitos

Para ejecutar las pruebas se necesitan:

- Docker y Docker Compose.
- Las dependencias especificadas en backend/requirements.txt, entre ellas pytest 9.2.0.
-  Una base de datos PostgreSQL dedicada exclusivamente a las pruebas.

Entre las dependencias principales se encuentran SQLAlchemy, Alembic, psycopg y pytest.

**Importante:** las pruebas no deben ejecutarse contra la base de datos de trabajo ni contra la base compartida de Neon. El proyecto exige utilizar una base de datos independiente mediante la variable `TEST_DATABASE_URL`.

## Ubicación de las pruebas

Las pruebas se encuentran dentro de `backend/tests/`, organizadas de la siguiente manera:

- backend/tests/models/ 
- backend/tests/services/
- backend/tests/api/
- backend/tests/fixtures/
- backend/tests/ml/
- backend/tests/conftest.py
  
### Pruebas de modelos

La carpeta `models/` contiene pruebas relacionadas con los modelos y el acceso a la base de datos.

Se comprueba la existencia de las 10 tablas esperadas, la integridad y las restricciones de los modelos, las relaciones entre facturas, productos y pedidos, así como la configuración de conexión a PostgreSQL.

### Pruebas de servicios

La carpeta `services/` contiene pruebas relacionadas con la lógica y los servicios del sistema de facturación.

Se evalúan los cálculos y totales de facturación, la numeración de facturas, la conversión de números a letras, la generación de documentos PDF, el formateo y la validación de datos, las operaciones de catálogo y pedidos, y el código de verificación.

### Pruebas de API

La carpeta `api/` contiene pruebas relacionadas con los endpoints y la seguridad de la API del sistema de facturación.

Se verifican la autenticación mediante API Key, el estado de la API, las operaciones de creación, consulta, anulación y duplicación de facturas, el historial, el cálculo del carrito, la configuración del logotipo y la gestión y facturación de pedidos B2B.

### Pruebas de ML

La carpeta ml/ contiene pruebas relacionadas con el funcionamiento del módulo de aprendizaje automático y el asistente del sistema de facturación.

Se verifican la estructura de los módulos de ML, las dependencias del entorno, la generación y validación de datos, la clasificación de intenciones, las consultas al catálogo de facturación, el entrenamiento y la evaluación del modelo, la generación de predicciones y el funcionamiento de la API del asistente.

### Prueba de fixtures

El directorio fixtures/ contiene archivos SQL para preparar datos de prueba. El archivo `usuarios_prueba.sql` registra una cuenta de administrador y una cuenta de empresa, junto con su cliente B2B asociado. También permite cargar los registros sin duplicarlos y actualiza los contadores de identificadores de la base de datos.

Este archivo es un recurso adicional para preparar datos de prueba cuando sean necesarios. No se ejecuta automáticamente al iniciar pytest.

### Archivo conftest.py

El archivo `conftest.py` contiene configuración compartida para pytest.

Agrega la carpeta `backend/` a la ruta de búsqueda de Python para que las pruebas puedan importar los módulos de la aplicación. Y registra la marca `integration`,y establece claves de prueba para la autenticación mediante API Key y la verificación HMAC cuando estas variables no están definidas en el entorno.

Una de sus funciones principales es validar que exista `TEST_DATABASE_URL` y que apunte a una base de datos dedicada a pruebas. Para evitar modificaciones accidentales en la base de trabajo, reemplaza las variables `DATABASE_URL` y `DATABASE_URL_UNPOOLED` por la dirección de la base de pruebas antes de importar la aplicación.

## Cómo ejecutar las pruebas con Docker

Para ejecutar las pruebas, primero es necesario tener Docker Desktop iniciado y ubicarse en la raíz del proyecto, donde se encuentra el archivo docker-compose.yml.

### Paso 1. Iniciar los contenedores

Ejecutar:

```bash
docker compose --env-file .env.local up -d --build
```

Este comando construye las imágenes necesarias e inicia los servicios definidos en Docker Compose.

El servicio PostgreSQL definido en `docker-compose.yml` está bajo el perfil opcional `local-db`, por lo que no se inicia automáticamente. Para las pruebas se utiliza una base de datos local independiente.

### Paso 2. Preparar la base de datos de pruebas

Ejecutar el siguiente comando:

```bash
bash scripts/preparar_db_pruebas.sh
```

Por defecto, el script utiliza los siguientes valores:

- Contenedor: `factura-ml-test-db`
- Puerto publicado: `55432`
- Usuario: `factura`
- Base de datos: `factura_test`

Al finalizar, el script indica que la base de datos está lista y muestra una dirección de conexión para utilizar como `TEST_DATABASE_URL`.

**Importante:** al ejecutar las pruebas dentro del contenedor `backend`, se debe utilizar `host.docker.internal` como host para acceder a PostgreSQL desde Docker Desktop.

### Paso 3. Aplicar las migraciones a la base de pruebas

Antes de ejecutar pytest, es necesario crear el esquema de la base de pruebas mediante las migraciones de Alembic.

Desde la raíz del proyecto, ejecutar:

```bash
docker compose --env-file .env.local exec -e DATABASE_URL="postgresql+psycopg://factura:factura@host.docker.internal:55432/factura_test" -e DATABASE_URL_UNPOOLED="postgresql+psycopg://factura:factura@host.docker.internal:55432/factura_test" backend alembic upgrade head
```

Este comando aplica las migraciones sobre la base local `factura_test`, sin utilizar la base de trabajo configurada en `.env.local`

### Paso 4. Ejecutar pytest

Una vez preparada la base de datos y aplicado el esquema, ejecutar:

```bash
docker compose --env-file .env.local exec -e TEST_DATABASE_URL="postgresql+psycopg://factura:factura@host.docker.internal:55432/factura_test" backend pytest -v
```

Este comando ejecuta pytest dentro del contenedor `backend` y proporciona la variable `TEST_DATABASE_URL` requerida por `conftest.py`.

La opción `-v` muestra los nombres de las pruebas y sus resultados.

### Paso 5. Revisar los resultados

Al finalizar, pytest muestra un resumen de las pruebas ejecutadas.

| Estado | Significado |
|---|---|
| `PASSED` | La prueba se ejecutó correctamente. |
| `FAILED` | La prueba se ejecutó, pero no cumplió una condición esperada. |
| `SKIPPED` | La prueba fue omitida por una condición definida en el código. |

## Pruebas que requieren DATABASE_URL

Algunas pruebas necesitan conectarse a PostgreSQL para comprobar el funcionamiento de la base de datos.

Por ejemplo, en `backend/tests/models/test_conexion.py` se encuentra una prueba de integración que utiliza la marca `integration` y la condición `skipif` para comprobar si existe `DATABASE_URL`.

Sin embargo, antes de ejecutar las pruebas, el archivo `backend/tests/conftest.py` exige que esté definida `TEST_DATABASE_URL` y que apunte a una base dedicada. Si esta variable no está definida o la dirección no cumple las condiciones de seguridad, pytest detiene la ejecución.

Cuando la conexión está correctamente configurada, `conftest.py` reemplaza las variables de conexión de la aplicación por la dirección de la base de pruebas.

### Diferencia entre DATABASE_URL y TEST_DATABASE_URL

- `DATABASE_URL`: dirección de conexión utilizada normalmente por el backend para acceder a la base de datos del sistema.
- `TEST_DATABASE_URL`: dirección exclusiva que debe utilizarse al ejecutar las pruebas automatizadas.

Para evitar que las pruebas modifiquen información real, se debe utilizar siempre una base de datos independiente cuyo nombre incluya `test` o `prueba`.

En el procedimiento con Docker Desktop, la dirección de conexión utilizada para las pruebas es:

```env
TEST_DATABASE_URL=postgresql+psycopg://factura:factura@host.docker.internal:55432/factura_test
```

La base de datos debe estar disponible y tener las migraciones aplicadas antes de ejecutar pytest.

## Detener el contenedor de pruebas

Cuando se hayan terminado las pruebas, se puede detener el contenedor PostgreSQL independiente con:

```bash
docker stop factura-ml-test-db
```

El contenedor y sus datos se conservan para poder volver a iniciarlo posteriormente mediante el script `scripts/preparar_db_pruebas.sh`.
